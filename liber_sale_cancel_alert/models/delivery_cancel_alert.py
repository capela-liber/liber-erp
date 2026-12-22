# -*- coding: utf-8 -*-
from odoo import fields, models


class DeliveryCancelAlert(models.Model):
    """One delivery of a sale cancelled by hand: what will not ship."""
    _name = 'liber.delivery.cancel.alert'
    _description = "Delivery cancelled by hand"
    _order = 'date desc, id desc'

    sale_id = fields.Many2one('sale.order', required=True, index=True,
                              ondelete='cascade')
    company_id = fields.Many2one(related='sale_id.company_id', store=True)
    picking_id = fields.Many2one('stock.picking', string="Delivery",
                                 ondelete='set null')
    user_id = fields.Many2one('res.users', string="Cancelled by")
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    summary = fields.Text(string="Not shipping")
    so_dismissed = fields.Boolean(string="Dismissed by sales")
    so_dismissed_uid = fields.Many2one('res.users', string="Dismissed by")
    so_dismissed_date = fields.Datetime(string="Dismissed on")

    def _line_text(self):
        self.ensure_one()
        when = fields.Datetime.context_timestamp(self, self.date)
        return self.env._(
            "%(delivery)s, cancelled by %(user)s on %(date)s: %(what)s",
            delivery=self.picking_id.name or "?",
            user=self.user_id.name or "?",
            date=when.strftime('%d/%m/%Y %H:%M'),
            what=(self.summary or '').replace('\n', '; '))
