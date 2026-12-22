# -*- coding: utf-8 -*-
"""'Add shipping' on an attached order: Meta Brasil dropship or nothing.

The freight still has to be quoted -- the customer pays it and the print
order needs the transporter's codes -- but there is no other road to pick:
no regular carrier, no pickup. Only the Meta Brasil methods are offered.
"""
from odoo import models


class ChooseDeliveryCarrier(models.TransientModel):
    _inherit = 'choose.delivery.carrier'

    def _compute_available_carrier(self):
        super()._compute_available_carrier()
        for wizard in self.filtered('order_id.shortage_origin_id'):
            wizard.available_carrier_ids = wizard.available_carrier_ids.filtered(
                lambda c: c.delivery_type == 'metabrasil')
