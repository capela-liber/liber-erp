# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.tools import float_compare


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    can_refuse_shortage = fields.Boolean(
        compute='_compute_can_refuse_shortage',
        help="Every open delivery backorder shows the button: it is the "
             "escape route, and the wizard says why a case cannot take it "
             "(no Meta title, Amazon, no postcode, nothing missing). Without "
             "a backorder nothing happens: the split is always Odoo's own.")
    shortage_sale_count = fields.Integer(
        string='Shortage Orders', compute='_compute_shortage_sale_count')

    @api.depends('state', 'backorder_id', 'picking_type_code')
    def _compute_can_refuse_shortage(self):
        # Every open backorder (owner's call, 17/12/2026: "it is an escape
        # route"). What used to hide the button now speaks in the wizard.
        for picking in self:
            picking.can_refuse_shortage = bool(
                picking.picking_type_code == 'outgoing'
                and picking.state in ('confirmed', 'waiting', 'assigned')
                and picking.backorder_id)

    def _shortage_open_moves(self):
        return self.move_ids.filtered(
            lambda m: m.state not in ('done', 'cancel'))

    def _shortage_missing_moves(self):
        return self._shortage_open_moves().filtered(
            lambda m: float_compare(
                m.product_uom_qty, m.quantity,
                precision_rounding=m.product_uom.rounding) > 0)

    def _shortage_ineligible_reason(self, move):
        """Why this missing move cannot go to dropship, or False."""
        self.ensure_one()
        if not move.sudo().sale_line_id:
            return self.env._("Not from a sale line")
        # By company, not by contact: in prod the company points at Meta's
        # "API" contact while the books' vendor lines sit on the company
        # card itself (3,244 against 12, 17/12/2026).
        printer = self.company_id.metabrasil_partner_id.commercial_partner_id
        sellers = move.product_id.seller_ids.filtered(
            lambda s: not s.company_id or s.company_id == self.company_id)
        if printer not in sellers.partner_id.commercial_partner_id:
            return self.env._("Meta Brasil does not print this title "
                              "for this company")
        return False

    def _compute_shortage_sale_count(self):
        # sudo: logistics opens deliveries without reading sales; a count of
        # the orders this delivery sent back is theirs to see.
        counts = dict(self.env['sale.order'].sudo()._read_group(
            [('shortage_picking_id', 'in', self.ids)],
            ['shortage_picking_id'], ['__count']))
        for picking in self:
            picking.shortage_sale_count = counts.get(picking, 0)

    def action_refuse_shortage(self):
        self.ensure_one()
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': self.id})
        wizard._load_lines()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Dropship the shortage"),
            'res_model': 'liber.shortage.refuse',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_view_shortage_sales(self):
        self.ensure_one()
        orders = self.env['sale.order'].sudo().search(
            [('shortage_picking_id', '=', self.id)])
        return {
            'type': 'ir.actions.act_window', 'res_model': 'sale.order',
            'name': self.env._("Attached Orders"),
            'view_mode': 'list,form', 'domain': [('id', 'in', orders.ids)],
        }
