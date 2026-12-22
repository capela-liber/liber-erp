# -*- coding: utf-8 -*-
"""The two orders a refused shortage leaves behind, and the lock on the new one.

The original order shrinks to what the depot ships; the shortage order carries
the rest, linked both ways, and is locked to the Meta Brasil dropship route.
The lock is the point: a shortage order that could turn back into an ordinary
sale would send the same books back to the depot that just refused them.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare

REASONS = [
    ('out_of_stock', 'Out of stock'),
    ('slow_restock', 'Restock too slow'),
    ('damaged', 'Damaged'),
    ('other', 'Other'),
]

# Changing any of these would make the shortage order serve someone else, or
# disown the order it came from.
LOCKED_FIELDS = ('partner_id', 'partner_shipping_id', 'company_id',
                   'shortage_origin_id')


def _dropship_route(env):
    return env.ref('stock_dropshipping.route_drop_shipping',
                   raise_if_not_found=False)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shortage_origin_id = fields.Many2one(
        'sale.order', string='Shortage Of', readonly=True, copy=False,
        index='btree_not_null', ondelete='restrict',
        help="The order whose delivery the depot could not complete. This "
             "order carries the refused quantity, locked to the Meta Brasil "
             "dropship route.")
    shortage_picking_id = fields.Many2one(
        'stock.picking', string='Refused By', readonly=True, copy=False,
        help="The delivery in which the depot refused this shortage.")
    shortage_reason = fields.Selection(
        REASONS, string='Refusal Reason', readonly=True, copy=False)
    shortage_child_ids = fields.One2many(
        'sale.order', 'shortage_origin_id', string='Shortage Orders',
        help="Orders created from shortages the depot refused on this one.")
    shortage_child_count = fields.Integer(
        string='Shortages', compute='_compute_shortage_child_count')
    shortage_freight_absorbed = fields.Monetary(
        string='Absorbed Freight', compute='_compute_shortage_freight_absorbed',
        store=True, currency_field='currency_id',
        help="What Meta Brasil charges to ship this attached order. The "
             "customer does not pay it -- the shortage is ours -- so it is "
             "the cost of the emergency route. Zero once cancelled.")
    shortage_pending = fields.Boolean(
        string='Shortage Awaiting Sales', compute='_compute_shortage_pending',
        store=True,
        help="A shortage order born from this one is still a quotation: "
             "sales has neither confirmed the dropship nor cancelled it.")

    @api.depends('shortage_child_ids')
    def _compute_shortage_child_count(self):
        for so in self:
            so.shortage_child_count = len(so.shortage_child_ids)

    @api.depends('shortage_origin_id', 'state', 'metabrasil_freight_cost')
    def _compute_shortage_freight_absorbed(self):
        for so in self:
            so.shortage_freight_absorbed = (
                so.metabrasil_freight_cost
                if so.shortage_origin_id and so.state != 'cancel' else 0.0)

    def set_delivery_line(self, carrier, amount):
        """An attached order never bills its freight: Meta Brasil's price is
        recorded as absorbed cost, and the customer's line says zero. This is
        also the road 'Update shipping cost' takes."""
        attached = self.filtered('shortage_origin_id')
        res = super(SaleOrder, self - attached).set_delivery_line(
            carrier, amount) if self - attached else True
        if attached:
            super(SaleOrder, attached).set_delivery_line(carrier, 0.0)
            attached.order_line.filtered('is_delivery').write({
                'shortage_billed_by_origin': True})
        return res

    @api.depends('shortage_child_ids.state')
    def _compute_shortage_pending(self):
        for so in self:
            so.shortage_pending = any(
                child.state in ('draft', 'sent') for child in so.shortage_child_ids)

    # ------------------------------------------------------------------
    # The lock
    # ------------------------------------------------------------------
    def write(self, vals):
        locked = [f for f in LOCKED_FIELDS if f in vals]
        if locked:
            for so in self.filtered('shortage_origin_id'):
                for fname in locked:
                    new = vals[fname]
                    if isinstance(new, models.BaseModel):
                        new = new.id
                    if (new or False) != (so[fname].id or False):
                        raise UserError(self.env._(
                            "%(order)s carries a shortage refused by the "
                            "depot: its customer, delivery address, company "
                            "and original order cannot change. Cancel it "
                            "instead.", order=so.name))
        if vals.get('carrier_id'):
            carrier = self.env['delivery.carrier'].browse(vals['carrier_id'])
            if carrier.delivery_type != 'metabrasil':
                for so in self.filtered('shortage_origin_id'):
                    raise UserError(self.env._(
                        "%s is a depot shortage: it ships only by Meta Brasil "
                        "dropship, so its freight method cannot change. You "
                        "may pick another Meta Brasil transporter.", so.name))
        return super().write(vals)

    def _fetch_duplicate_orders(self):
        """An attached order shares customer and reference with its
        original on purpose: that is a family, not a duplicate. Everything
        else still warns -- the warning matters."""
        result = super()._fetch_duplicate_orders()
        for order in self.filtered(lambda o: o.id in result):
            origin = order.shortage_origin_id or order
            family = origin | origin.shortage_child_ids
            if order in family and len(family) > 1:
                result[order.id] = set(result[order.id]) - set(family.ids)
                if not result[order.id]:
                    del result[order.id]
        return result

    def _shortage_origin_keeps_invoice(self):
        """Does this order's invoice already cover a shortage sent to
        dropship? No for an ordinary sale: the original shrinks and each
        order invoices what it delivers. A channel whose orders arrive with
        their fiscal note already issued (the Olist bridge) answers yes."""
        self.ensure_one()
        return False

    def _shortage_shipping_partner(self):
        """Where the attached order ships: the original's delivery address.
        A channel that keeps the address elsewhere (the Olist bridge) can
        supply it."""
        self.ensure_one()
        return self.partner_shipping_id

    def _shortage_has_delivery_zip(self):
        """Can Meta Brasil quote and deliver? It needs a postcode. Asked
        before anything is created."""
        self.ensure_one()
        return bool(self.partner_shipping_id.zip)

    def _shortage_meta_carrier(self):
        """The Meta Brasil freight method this company can use."""
        self.ensure_one()
        carrier = self.env.ref('liber_metabrasil.delivery_carrier_metabrasil',
                               raise_if_not_found=False)
        if (carrier and carrier.active
                and carrier.company_id in (self.company_id, self.env['res.company'])):
            return carrier
        return self.env['delivery.carrier'].search([
            ('delivery_type', '=', 'metabrasil'),
            ('company_id', 'in', [self.company_id.id, False])], limit=1)

    def _shortage_preset_freight(self):
        """Born with the Meta Brasil freight already quoted.

        Sales only confirms or cancels: the transporter comes from the
        carrier's own rule (cheapest or fastest), as any automatic quote
        does. If Meta Brasil cannot quote right now, the method stays set and
        the order says so -- 'Update shipping cost' quotes again.
        """
        self.ensure_one()
        carrier = self._shortage_meta_carrier()
        if not carrier:
            self.message_post(body=self.env._(
                "No Meta Brasil freight method is set up: the shortage order "
                "cannot be quoted."))
            return
        self.carrier_id = carrier
        try:
            result = carrier.rate_shipment(self)
        except UserError as error:
            result = {'success': False, 'error_message': str(error)}
        if result.get('success'):
            self.set_delivery_line(carrier, result['price'])
            self.message_post(body=self.env._(
                "Meta Brasil dropship freight quoted: %(carrier)s, "
                "%(days)s day(s), %(cost)s absorbed by us -- the customer "
                "pays no freight for our shortage.",
                carrier=self.metabrasil_carrier_name,
                days=self.metabrasil_delivery_days,
                cost=self.currency_id.format(self.metabrasil_freight_cost)))
        else:
            self.message_post(body=self.env._(
                "Meta Brasil could not quote the freight now (%s). The method "
                "is set: use 'Update shipping cost' before confirming.",
                result.get('error_message') or ''))

    def _shortage_check_confirmable(self):
        """A shortage order confirms only as a Meta Brasil dropship."""
        self.ensure_one()
        dropship = _dropship_route(self.env)
        goods = self.order_line.filtered(
            lambda l: not l.display_type and l.product_id.type == 'consu'
            and not l.is_delivery)
        off_route = goods.filtered(lambda l: dropship not in l.route_ids)
        if off_route:
            raise UserError(self.env._(
                "%(order)s is a depot shortage and ships only by Meta Brasil "
                "dropship. These lines lost the dropship route: %(lines)s",
                order=self.name,
                lines=", ".join(off_route.product_id.mapped('display_name'))))
        if (self.carrier_id.delivery_type != 'metabrasil'
                or not self.metabrasil_carrier_code):
            raise UserError(self.env._(
                "%s is a depot shortage shipped by Meta Brasil and its "
                "freight is not quoted yet: use 'Update shipping cost' before "
                "confirming.", self.name))

    def _action_confirm(self):
        for so in self.filtered('shortage_origin_id'):
            so._shortage_check_confirmable()
        res = super()._action_confirm()
        for so in self.filtered('shortage_origin_id'):
            so._shortage_print_order_to_meta_api()
            so._shortage_confirm_print_order()
            so.shortage_origin_id.message_post(body=self.env._(
                "Shortage order %(order)s confirmed: the refused books ship "
                "by Meta Brasil dropship.", order=so._get_html_link()))
        return res

    def _shortage_print_order_to_meta_api(self):
        """Odoo buys from the vendor line, which may sit on Meta's company
        card; Meta Brasil's integration only sends the print order of the
        contact set on the company (in prod, its "API" contact). Move this
        order's draft print order there, or it would wait forever unsent."""
        self.ensure_one()
        printer = self.company_id.metabrasil_partner_id
        if not printer:
            return
        orders = self.sudo().order_line.purchase_line_ids.order_id.filtered(
            lambda po: po.state in ('draft', 'sent')
            and po.partner_id != printer
            and po.partner_id.commercial_partner_id
            == printer.commercial_partner_id
            # only a print order that serves this attached order alone
            and po.order_line.sale_line_id.order_id == self)
        orders.write({'partner_id': printer.id})

    def _shortage_confirm_print_order(self):
        """Confirming the attached order IS the decision to dropship (owner's
        call, 17/12/2026): its Meta print order is confirmed -- and so sent --
        right away, instead of waiting as an RFQ for someone to remember it.

        If Meta Brasil refuses it, liber_metabrasil raises, and that rolls
        back this confirmation too: sales sees Meta's reason at once, the
        attached order stays a quotation, and confirming again resends."""
        self.ensure_one()
        printer = self.company_id.metabrasil_partner_id
        orders = self.sudo().order_line.purchase_line_ids.order_id.filtered(
            lambda po: po.state in ('draft', 'sent')
            and po.partner_id == printer
            and po.order_line.sale_line_id.order_id == self)
        if orders:
            orders.button_confirm()

    def _action_cancel(self):
        res = super()._action_cancel()
        for so in self.filtered('shortage_origin_id'):
            so.shortage_origin_id.message_post(body=self.env._(
                "Shortage order %(order)s was cancelled: its books will not be "
                "served.", order=so._get_html_link()))
            if any(so.order_line.mapped('shortage_billed_by_origin')):
                so.shortage_origin_id.message_post(body=self.env._(
                    "These books were already invoiced on %s: refunding the "
                    "customer is up to finance.", so.shortage_origin_id.name))
        return res

    # ------------------------------------------------------------------
    # Navigation between the two orders
    # ------------------------------------------------------------------
    def action_view_shortage_origin(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'sale.order',
            'view_mode': 'form', 'res_id': self.shortage_origin_id.id,
        }

    def action_view_shortage_children(self):
        self.ensure_one()
        children = self.shortage_child_ids
        action = {'type': 'ir.actions.act_window', 'res_model': 'sale.order'}
        if len(children) == 1:
            action.update(view_mode='form', res_id=children.id)
        else:
            action.update(
                name=self.env._("Attached orders of %s", self.name),
                view_mode='list,form',
                domain=[('id', 'in', children.ids)])
        return action


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    shortage_origin_line_id = fields.Many2one(
        'sale.order.line', string='Shortage Of Line', readonly=True,
        copy=False, index='btree_not_null', ondelete='restrict')
    shortage_line_ids = fields.One2many(
        'sale.order.line', 'shortage_origin_line_id', string='Shortage Lines')
    shortage_qty_refused = fields.Float(
        string='Refused Quantity', readonly=True, copy=False,
        digits='Product Unit',
        help="On a shortage line: how much the depot refused, and so the "
             "most this line may ask for. On an original line: the total "
             "refused into shortage orders.")
    shortage_qty_kept = fields.Float(
        string='Kept for Dropship', readonly=True, copy=False,
        digits='Product Unit',
        help="On an original line already invoiced: the refused quantity "
             "that stays on this line, because the invoice already covers it. "
             "The attached order delivers it, and that delivery counts here.")
    shortage_billed_by_origin = fields.Boolean(
        string='Invoiced on the Original', readonly=True, copy=False,
        help="On an attached order: the original order already invoiced this "
             "line (a marketplace order arrives invoiced), so this one only "
             "delivers it and never invoices.")
    shortage_qty_unserved = fields.Float(
        string='Not Served', compute='_compute_shortage_summary',
        digits='Product Unit',
        help="Refused quantity that no shortage order is carrying any more: "
             "cancelled, or reduced by sales.")
    shortage_summary = fields.Char(
        string='Shortage', compute='_compute_shortage_summary',
        help="Where the quantity the depot refused went.")

    @api.depends('shortage_line_ids.product_uom_qty', 'shortage_line_ids.state',
                 'shortage_line_ids.shortage_qty_refused',
                 'shortage_line_ids.order_id.name')
    def _compute_shortage_summary(self):
        for line in self:
            children = line.shortage_line_ids
            if not children:
                line.shortage_qty_unserved = 0.0
                line.shortage_summary = False
                continue
            not_served = 0.0
            parts = []
            for child in children:
                if child.state == 'cancel':
                    not_served += child.shortage_qty_refused
                else:
                    not_served += max(
                        child.shortage_qty_refused - child.product_uom_qty, 0.0)
                    parts.append(self.env._(
                        "%(qty)s in %(order)s",
                        qty=f"{child.product_uom_qty:g}",
                        order=child.order_id.name))
            line.shortage_qty_unserved = not_served
            summary = ", ".join(parts)
            if not_served:
                summary = (summary + "; " if summary else "") + self.env._(
                    "%s not served", f"{not_served:g}")
            line.shortage_summary = summary

    # -- the original keeps an invoiced shortage --------------------------
    def _get_qty_procurement(self, previous_product_uom_qty=False):
        """What the attached order delivers is not the depot's to ship:
        without this, the next stock rule run would bring it back."""
        qty = super()._get_qty_procurement(previous_product_uom_qty)
        return qty + self.shortage_qty_kept

    @api.depends('shortage_line_ids.qty_delivered',
                 'shortage_line_ids.shortage_billed_by_origin')
    def _compute_qty_delivered(self):
        super()._compute_qty_delivered()
        for line in self.filtered('shortage_qty_kept'):
            line.qty_delivered += sum(
                child.product_uom_id._compute_quantity(
                    child.qty_delivered, line.product_uom_id)
                for child in line.shortage_line_ids
                if child.shortage_billed_by_origin and child.state != 'cancel')

    @api.depends('shortage_billed_by_origin')
    def _compute_qty_to_invoice(self):
        super()._compute_qty_to_invoice()
        self.filtered('shortage_billed_by_origin').qty_to_invoice = 0.0

    @api.depends('shortage_billed_by_origin')
    def _compute_invoice_status(self):
        super()._compute_invoice_status()
        self.filtered('shortage_billed_by_origin').invoice_status = 'no'

    @api.constrains('product_id', 'route_ids', 'product_uom_qty', 'order_id')
    def _check_shortage_lock(self):
        dropship = _dropship_route(self.env)
        for line in self:
            order = line.order_id
            if (not order.shortage_origin_id or line.display_type
                    or line.is_delivery or line.product_id.type != 'consu'):
                continue
            origin = line.shortage_origin_line_id
            if not origin:
                raise ValidationError(self.env._(
                    "%s carries a depot shortage: it cannot receive new "
                    "products, only the refused ones.", order.name))
            if line.product_id != origin.product_id:
                raise ValidationError(self.env._(
                    "%s carries a depot shortage: its products cannot be "
                    "swapped.", order.name))
            if dropship not in line.route_ids:
                raise ValidationError(self.env._(
                    "%s carries a depot shortage and ships only by Meta "
                    "Brasil dropship: the dropship route cannot be removed.",
                    order.name))
            if float_compare(
                    line.product_uom_qty, line.shortage_qty_refused,
                    precision_rounding=line.product_uom_id.rounding) > 0:
                raise ValidationError(self.env._(
                    "%(order)s: the depot refused %(qty)s of %(product)s; the "
                    "shortage order may ask for less, never more.",
                    order=order.name, qty=f"{line.shortage_qty_refused:g}",
                    product=line.product_id.display_name))
