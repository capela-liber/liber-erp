# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shortage_olist_order_id = fields.Many2one(
        'olist.order', string='Olist Order',
        compute='_compute_shortage_olist_order_id',
        help="The Olist order this attached order serves: the one the "
             "original sale came from.")

    def _compute_shortage_olist_order_id(self):
        for so in self:
            origin = so.shortage_origin_id or so
            so.shortage_olist_order_id = origin.sudo().olist_order_ids[:1]

    def _shortage_origin_keeps_invoice(self):
        """An Olist order arrives with its fiscal note issued for everything:
        the original keeps it, and the attached order only delivers."""
        return bool(self.sudo().olist_order_ids) or super()._shortage_origin_keeps_invoice()

    # ------------------------------------------------------------------
    # The delivery address lives in Olist
    # ------------------------------------------------------------------
    # Sales imported before 17/12/2026 have no address in Odoo (Olist ships
    # with its own label); liber_olist now reads it from the order detail at
    # import, and these hooks reach the older ones the same way.

    def _shortage_olist_order(self):
        self.ensure_one()
        return self.sudo().olist_order_ids[:1]

    def _shortage_has_delivery_zip(self):
        if super()._shortage_has_delivery_zip():
            return True
        olist = self._shortage_olist_order()
        return bool(olist and (olist._endereco_vals('endereco_entrega')
                               or olist._endereco_vals('cliente')))

    def _shortage_shipping_partner(self):
        partner = super()._shortage_shipping_partner()
        olist = self._shortage_olist_order()
        if partner.zip or not olist:
            return partner
        return olist._contato_de_entrega(self.partner_id)
