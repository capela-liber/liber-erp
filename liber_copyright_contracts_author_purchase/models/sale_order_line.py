# -*- coding: utf-8 -*-
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _get_pricelist_kwargs(self):
        """Tell the price list who is buying (see product_pricelist.py).
        Only the "own works" rule reads it; every other rule ignores it.

        Like any price list, it is read when the line is priced: choose the
        customer first, or use "Update prices" after changing it."""
        kwargs = super()._get_pricelist_kwargs()
        partner = self.order_id.partner_id
        if partner:
            kwargs["edlab_buyer"] = partner
            kwargs["edlab_company"] = self.order_id.company_id
        return kwargs
