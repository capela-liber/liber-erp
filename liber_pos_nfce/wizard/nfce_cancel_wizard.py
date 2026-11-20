# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.liber_nfe_focus.models.focus_client import FocusError


class PosNfceCancelWizard(models.TransientModel):
    _name = 'liber.pos.nfce.cancel.wizard'
    _description = 'Cancelamento de NFC-e'

    order_id = fields.Many2one('pos.order', string='Pedido', required=True,
                               readonly=True)
    justificativa = fields.Text(
        string='Justificativa', required=True,
        help="Vai para a SEFAZ como está. Entre 15 e 255 caracteres.")

    def action_cancelar(self):
        self.ensure_one()
        order = self.order_id
        if not order.nfce_pode_cancelar:
            raise UserError(_(
                "O prazo de 30 minutos para cancelar a NFC-e de %s passou.",
                order.name))
        try:
            resposta = order._nfce_client(order.nfce_ambiente).cancelar_nfce(
                order.nfce_ref, self.justificativa)
        except FocusError as exc:
            raise UserError(_("Focus: %s", exc.message)) from exc
        order._nfce_aplicar_resposta(resposta)
        if order.nfce_status != 'cancelado':
            raise UserError(_(
                "A SEFAZ não cancelou a NFC-e de %(pedido)s: %(msg)s",
                pedido=order.name, msg=order.nfce_mensagem or ''))
        order.message_post(body=_(
            "NFC-e cancelada. Justificativa: %s", self.justificativa))
        return {'type': 'ir.actions.act_window_close'}
