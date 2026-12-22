# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SupportTicket(models.Model):
    _inherit = 'liber.support.ticket'

    olist_order_id = fields.Many2one(
        'olist.order', string="Pedido do Olist",
        compute='_compute_olist_order_id',
        help="O pedido do Olist de quem escreveu, achado pelo e-mail do "
             "comprador. O botão \"Levar ao pedido\" muda a conversa para ele.")

    olist_chamado_fechado = fields.Boolean(related='stage_id.is_closed')

    @api.depends('email_from', 'name')
    def _compute_olist_order_id(self):
        Pedido = self.env['olist.order']
        for chamado in self:
            chamado.olist_order_id = Pedido._sac_pedido_do_comprador(
                chamado.email_from, chamado.name)

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """Comprador do Olist escrevendo ao Atendimento: vai para o pedido.

        Só e-mail NOVO passa por aqui; resposta a chamado existente entra pelo
        message_update do chamado e fica nele.
        """
        pedido = self.env['olist.order']._sac_pedido_do_comprador(
            msg_dict.get('email_from'), msg_dict.get('subject'))
        if pedido:
            responsavel = pedido.account_id.sac_responsavel_id.partner_id
            if responsavel:
                pedido.message_subscribe(partner_ids=responsavel.ids)
            return pedido
        return super().message_new(msg_dict, custom_values=custom_values)

    def action_levar_ao_pedido(self):
        """A conversa do chamado vai inteira para o pedido; o chamado fecha."""
        fechado = self.env.ref('liber_support.stage_closed')
        for chamado in self:
            pedido = chamado.olist_order_id
            if not pedido:
                raise UserError(_(
                    "Quem escreveu este chamado não é comprador de um pedido "
                    "do Olist."))
            pedido._sac_recebe_conversa(chamado)
            pedido.message_post(
                body=Markup(_("Conversa trazida do chamado %s do Atendimento "
                              "por %s.")) % (chamado.number, self.env.user.name),
                message_type='comment', subtype_xmlid='mail.mt_note')
            chamado.stage_id = fechado
            chamado.message_post(
                body=Markup(_("Conversa levada ao pedido %s do Olist, onde o "
                              "atendimento continua.")) % (pedido.numero,),
                message_type='comment', subtype_xmlid='mail.mt_note')
        if len(self) == 1:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'olist.order',
                'res_id': self.olist_order_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return True
