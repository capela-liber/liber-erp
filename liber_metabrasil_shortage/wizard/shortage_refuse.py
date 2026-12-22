# -*- coding: utf-8 -*-
"""The depot refuses a shortage.

What it does, in one transaction:

1. the delivery's moves drop the refused quantity, so what is left is fully
   reserved and ships;
2. the original sale lines drop the same quantity (without re-running the
   stock rules: the moves were already adjusted by hand);
3. a new quotation is born with the refused lines, linked to the original,
   on the dropship route. No activity: the order's own banner and the
   'Shortage Awaiting Sales' filter already say what is pending.

The depot needs no sales rights for this: the sale side runs as superuser,
and the chatter says who refused what.
"""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

from ..models.sale_order import REASONS, _dropship_route


class ShortageRefuse(models.TransientModel):
    _name = 'liber.shortage.refuse'
    _description = 'Refuse a Depot Shortage'

    picking_id = fields.Many2one(
        'stock.picking', string='Delivery', required=True, readonly=True,
        ondelete='cascade')
    reason = fields.Selection(
        REASONS, string='Reason', required=True, default='out_of_stock')
    note = fields.Text(string='Note')
    line_ids = fields.One2many(
        'liber.shortage.refuse.line', 'wizard_id', string='Shortage')
    block_reason = fields.Char(
        string='Blocked', readonly=True,
        help="Why this delivery's shortage cannot be refused at all.")

    # ------------------------------------------------------------------
    def _get_block_reason(self):
        """A reason the whole delivery cannot refuse, or False."""
        self.ensure_one()
        picking = self.picking_id
        company = picking.company_id
        if not (company.metabrasil_enabled and company.metabrasil_partner_id):
            return self.env._(
                "%s does not work with Meta Brasil: a refused shortage would "
                "have nowhere to go.", company.name)
        if not picking.backorder_id:
            return self.env._(
                "%s is not a backorder: the dropship only happens on the "
                "backorder Odoo creates when a delivery is validated.",
                picking.name)
        sale = picking.sale_id.sudo()
        if not sale:
            return self.env._(
                "%s does not come from a sale: there is no customer order "
                "to send to sales as dropship.", picking.name)
        if not picking._shortage_missing_moves():
            return self.env._(
                "Nothing is missing on %s: every book is reserved and ships "
                "from the depot.", picking.name)
        if not sale._shortage_has_delivery_zip():
            return self.env._(
                "%(order)s has no delivery postcode: Meta Brasil can neither "
                "quote the freight nor deliver. Fill in the delivery address "
                "of %(customer)s first.", order=sale.name,
                customer=sale.partner_shipping_id.display_name)
        if 'liber.amazon.unit' in self.env:
            partners = picking.partner_id | picking.sale_id.sudo().partner_id
            units = self.env['liber.amazon.unit'].sudo().search_count([
                '|', ('partner_id', 'in', partners.commercial_partner_id.ids
                      + partners.ids),
                ('shipping_partner_id', 'in', partners.ids)])
            if units:
                return self.env._(
                    "Amazon deliveries cannot be refused: Meta Brasil would "
                    "have to deliver to an Amazon fulfilment centre, which "
                    "takes a booking and a fiscal note per purchase order. "
                    "Confirm the shortage on Vendor Central instead.")
        return False

    def _load_lines(self):
        self.ensure_one()
        self.block_reason = self._get_block_reason()
        picking = self.picking_id
        commands = []
        for move in picking._shortage_missing_moves():
            missing = move.product_uom_qty - move.quantity
            reason = picking._shortage_ineligible_reason(move)
            commands.append(Command.create({
                'move_id': move.id,
                'qty_missing': missing,
                'qty_refuse': 0.0 if reason else missing,
                'ineligible_reason': reason,
            }))
        self.line_ids = commands

    # ------------------------------------------------------------------
    def action_confirm(self):
        self.ensure_one()
        if self.block_reason:
            raise UserError(self.block_reason)
        lines = self.line_ids.filtered(
            lambda l: not l.ineligible_reason and float_compare(
                l.qty_refuse, 0.0,
                precision_rounding=l.move_id.product_uom.rounding) > 0)
        if not lines:
            raise UserError(self.env._(
                "Nothing to refuse: set a quantity on at least one title "
                "Meta Brasil prints."))
        picking = self.picking_id
        sale = picking.sale_id.sudo()

        plan = []
        for line in lines:
            move = line.move_id
            rounding = move.product_uom.rounding
            if float_compare(line.qty_refuse, line.qty_missing,
                             precision_rounding=rounding) > 0:
                raise UserError(self.env._(
                    "%(product)s: only %(qty)s are missing; the reserved "
                    "books ship.", product=move.product_id.display_name,
                    qty=f"{line.qty_missing:g}"))
            sale_line = move.sudo().sale_line_id
            qty_line = move.product_uom._compute_quantity(
                line.qty_refuse, sale_line.product_uom_id)
            remaining = sale_line.product_uom_qty - qty_line
            # A channel whose fiscal note covers the whole order (Olist) keeps
            # the original whole even before that note is linked to the sale
            # lines in Odoo: the note exists either way.
            keeps = sale._shortage_origin_keeps_invoice()
            billed = keeps or float_compare(
                sale_line.qty_invoiced, remaining,
                precision_rounding=sale_line.product_uom_id.rounding) > 0
            if billed and not keeps:
                # Ordinary sale: invoices are independent, so the original
                # would end up invoiced above what it ships.
                raise UserError(self.env._(
                    "%(product)s on %(order)s is already invoiced for "
                    "%(invoiced)s: refusing would leave the invoice above "
                    "what ships. A partial credit note has to come first -- "
                    "talk to finance.",
                    product=move.product_id.display_name, order=sale.name,
                    invoiced=f"{sale_line.qty_invoiced:g}"))
            # Otherwise (a marketplace order arrives invoiced for all of it)
            # the original stays whole -- it is the fiscal document -- and
            # the attached order only delivers.
            plan.append((move, line.qty_refuse, sale_line, qty_line, billed))

        # 1. the delivery keeps only what is reserved
        for move, qty, _sale_line, _qty_line, _billed in plan:
            left = move.product_uom_qty - qty
            if float_is_zero(left, precision_rounding=move.product_uom.rounding):
                # the books go by dropship: not a silent cancellation
                move.with_context(liber_no_cancel_alert=True)._action_cancel()
            else:
                move.product_uom_qty = left
                move._recompute_state()

        # 2. the original order shrinks with it -- moves already adjusted,
        #    so the stock rules must not run again
        was_locked = sale.locked
        if was_locked:
            sale.action_unlock()
        for _move, _qty, sale_line, qty_line, billed in plan:
            if billed:
                sale_line.with_context(skip_procurement=True).write({
                    'shortage_qty_refused':
                        sale_line.shortage_qty_refused + qty_line,
                    'shortage_qty_kept': sale_line.shortage_qty_kept + qty_line,
                })
                continue
            # Price and its computed twin ride along: the unit price depends
            # on the quantity, and a smaller quantity must not reprice what
            # the customer already agreed to pay.
            sale_line.with_context(skip_procurement=True).write({
                'product_uom_qty': sale_line.product_uom_qty - qty_line,
                'shortage_qty_refused': sale_line.shortage_qty_refused + qty_line,
                'price_unit': sale_line.price_unit,
                'technical_price_unit': sale_line.technical_price_unit,
            })
        if was_locked:
            sale.action_lock()

        # 3. the shortage order, locked to dropship
        shortage = self._create_shortage_order(sale, plan)

        reason = dict(self._fields['reason']._description_selection(self.env))[
            self.reason]
        note = (" " + self.note) if self.note else ""
        body = self.env._(
            "Shortage refused by the depot (%(reason)s)%(note)s: it went back "
            "to sales as %(order)s, locked to Meta Brasil dropship.",
            reason=reason, note=note, order=shortage._get_html_link())
        picking.message_post(body=body)
        sale.message_post(body=body)
        shortage.message_post(body=self.env._(
            "Refused by the depot in %(picking)s, from %(order)s "
            "(%(reason)s)%(note)s.", picking=picking._get_html_link(),
            order=sale._get_html_link(), reason=reason, note=note))
        return {'type': 'ir.actions.act_window_close'}

    def _create_shortage_order(self, sale, plan):
        dropship = _dropship_route(self.env)
        lines = []
        for _move, _qty, sale_line, qty_line, billed in plan:
            lines.append(Command.create({
                'product_id': sale_line.product_id.id,
                'name': sale_line.name,
                'product_uom_qty': qty_line,
                'product_uom_id': sale_line.product_uom_id.id,
                'discount': sale_line.discount,
                'tax_ids': [Command.set(sale_line.tax_ids.ids)],
                'route_ids': [Command.set(dropship.ids)],
                'shortage_origin_line_id': sale_line.id,
                'shortage_qty_refused': qty_line,
                'shortage_billed_by_origin': billed,
            }))
        order = self.env['sale.order'].sudo().create({
            'partner_id': sale.partner_id.id,
            'partner_invoice_id': sale.partner_invoice_id.id,
            'partner_shipping_id': sale._shortage_shipping_partner().id,
            'pricelist_id': sale.pricelist_id.id,
            'team_id': sale.team_id.id,
            'user_id': sale.user_id.id,
            'payment_term_id': sale.payment_term_id.id,
            'fiscal_position_id': sale.fiscal_position_id.id,
            'company_id': sale.company_id.id,
            'warehouse_id': sale.warehouse_id.id,
            'client_order_ref': sale.client_order_ref,
            'origin': self.env._("Shortage of %(order)s (%(picking)s)",
                                 order=sale.name,
                                 picking=self.picking_id.name),
            'shortage_origin_id': sale.id,
            'shortage_picking_id': self.picking_id.id,
            'shortage_reason': self.reason,
            'order_line': lines,
        })
        # The customer keeps the price of the original sale, not today's
        # list price. Odoo treats a price as hand-set when it differs from
        # technical_price_unit (the computed one) -- exactly what the screen
        # sends when someone types a price -- so it survives recomputation.
        for line in order.order_line.filtered('shortage_origin_line_id'):
            price = line.shortage_origin_line_id.price_unit
            if line.currency_id.compare_amounts(line.price_unit, price):
                line.write({'price_unit': price,
                            'technical_price_unit': line.technical_price_unit})
        order._shortage_preset_freight()
        return order


class ShortageRefuseLine(models.TransientModel):
    _name = 'liber.shortage.refuse.line'
    _description = 'Refuse a Depot Shortage: Line'

    wizard_id = fields.Many2one(
        'liber.shortage.refuse', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True)
    product_id = fields.Many2one(related='move_id.product_id', string='Title')
    product_uom = fields.Many2one(related='move_id.product_uom', string='Unit')
    qty_missing = fields.Float(
        string='Missing', readonly=True, digits='Product Unit',
        help="Ordered minus reserved on this delivery.")
    qty_refuse = fields.Float(
        string='Refuse', digits='Product Unit',
        help="How much goes back to sales. Lower it when part of the "
             "shortage is arriving soon: that part stays on this delivery.")
    ineligible_reason = fields.Char(
        string='Cannot Refuse', readonly=True,
        help="Why this title stays on the delivery, waiting for stock.")
