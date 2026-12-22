# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DeliveryCancelAlert(models.Model):
    _inherit = 'liber.delivery.cancel.alert'

    olist_dismissed = fields.Boolean(string="Dispensado pelo B2C")
    olist_dismissed_uid = fields.Many2one('res.users', string="Dispensado por (B2C)")
    olist_dismissed_date = fields.Datetime(string="Dispensado em (B2C)")


class OlistOrder(models.Model):
    _inherit = 'olist.order'

    envio_cancelado = fields.Boolean(
        string="Envio cancelado", store=True, compute_sudo=True,
        compute='_compute_envio_cancelado',
        help="Uma saída desta venda foi cancelada à mão no Odoo e o B2C "
             "ainda não dispensou o aviso.")
    envio_cancelado_texto = fields.Text(
        string="O que não vai sair", compute_sudo=True,
        compute='_compute_envio_cancelado_texto')

    def _alertas_abertos(self):
        self.ensure_one()
        return self.sale_order_id.delivery_cancel_alert_ids.filtered(
            lambda a: not a.olist_dismissed)

    @api.depends('sale_order_id.delivery_cancel_alert_ids.olist_dismissed')
    def _compute_envio_cancelado(self):
        for pedido in self:
            pedido.envio_cancelado = bool(pedido._alertas_abertos())

    @api.depends('sale_order_id.delivery_cancel_alert_ids.olist_dismissed',
                 'sale_order_id.delivery_cancel_alert_ids.summary')
    def _compute_envio_cancelado_texto(self):
        for pedido in self:
            pedido.envio_cancelado_texto = '\n'.join(
                a._line_text() for a in pedido._alertas_abertos())

    def action_dispensar_envio_cancelado(self):
        for pedido in self:
            abertos = pedido.sudo()._alertas_abertos()
            if not abertos:
                continue
            texto = '; '.join(a._line_text() for a in abertos)
            abertos.write({'olist_dismissed': True,
                           'olist_dismissed_uid': self.env.uid,
                           'olist_dismissed_date': fields.Datetime.now()})
            pedido.message_post(body=self.env._(
                "Aviso de envio cancelado dispensado por %(user)s: %(what)s",
                user=self.env.user.name, what=texto))
        return True
