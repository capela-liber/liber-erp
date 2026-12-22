# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    delivery_cancel_alert_ids = fields.One2many(
        'liber.delivery.cancel.alert', 'sale_id')
    delivery_cancel_pending = fields.Boolean(
        string="Delivery cancelled", store=True,
        compute='_compute_delivery_cancel_pending',
        help="A delivery of this sale was cancelled by hand, and sales has "
             "not dismissed the warning yet.")
    delivery_cancel_text = fields.Text(compute='_compute_delivery_cancel_text')

    @api.depends('delivery_cancel_alert_ids.so_dismissed')
    def _compute_delivery_cancel_pending(self):
        for so in self:
            so.delivery_cancel_pending = any(
                not a.so_dismissed for a in so.delivery_cancel_alert_ids)

    @api.depends('delivery_cancel_alert_ids.so_dismissed',
                 'delivery_cancel_alert_ids.summary')
    def _compute_delivery_cancel_text(self):
        for so in self:
            open_ = so.delivery_cancel_alert_ids.filtered(
                lambda a: not a.so_dismissed)
            so.delivery_cancel_text = '\n'.join(a._line_text() for a in open_)

    def action_dismiss_delivery_cancel(self):
        for so in self:
            open_ = so.delivery_cancel_alert_ids.filtered(
                lambda a: not a.so_dismissed)
            if not open_:
                continue
            open_.write({'so_dismissed': True,
                         'so_dismissed_uid': self.env.uid,
                         'so_dismissed_date': fields.Datetime.now()})
            so.message_post(body=self.env._(
                "Warning dismissed by %(user)s: %(what)s",
                user=self.env.user.name,
                what='; '.join(a._line_text() for a in open_)))
        return True


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def write(self, vals):
        # sales lowering a quantity cancels moves on purpose: no warning
        if 'product_uom_qty' in vals:
            self = self.with_context(liber_no_cancel_alert=True)
        return super().write(vals)
