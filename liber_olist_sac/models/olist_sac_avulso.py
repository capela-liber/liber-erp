# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class OlistSacAvulso(models.Model):
    """O e-mail do SAC que não disse de que pedido fala.

    Não é chamado nem fila paralela: é a sala de espera até alguém dizer qual
    é o pedido. Vinculado, a conversa inteira MUDA para o histórico do pedido
    — o quadro do SAC continua sendo um só, o dos pedidos.
    """
    _name = 'olist.sac.avulso'
    _description = "E-mail do SAC sem pedido"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _primary_email = 'email_from'
    _order = 'create_date desc, id desc'

    name = fields.Char("Assunto", required=True, default="(sem assunto)")
    email_from = fields.Char("De")
    account_id = fields.Many2one(
        'olist.account', string="Conta", index=True, ondelete='set null')
    company_id = fields.Many2one(
        'res.company', string="Empresa", index=True,
        compute='_compute_company_id', store=True, readonly=False,
        default=lambda self: self.env.company)
    order_id = fields.Many2one(
        'olist.order', string="Pedido",
        domain="[('company_id', '=', company_id)]",
        help="O pedido de que este e-mail fala. Escolha e clique em Vincular: "
             "a conversa vai inteira para o histórico dele.")
    state = fields.Selection([
        ('novo', "Novo"),
        ('vinculado', "Vinculado"),
        ('baixado', "Baixado"),
        ('descartado', "Descartado"),
    ], string="Situação", default='novo', required=True, index=True,
        tracking=True,
        help="Baixado: atendido sem precisar de pedido (uma pergunta "
             "respondida, por exemplo). Descartado: spam, propaganda, engano.")
    baixa_por = fields.Many2one('res.users', "Baixa dada por", readonly=True)
    baixa_em = fields.Datetime("Baixa em", readonly=True)

    @api.depends('account_id')
    def _compute_company_id(self):
        for avulso in self:
            if avulso.account_id:
                avulso.company_id = avulso.account_id.company_id

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        valores = dict(custom_values or {})
        valores.setdefault('name', msg_dict.get('subject') or _("(sem assunto)"))
        valores.setdefault('email_from', msg_dict.get('email_from'))
        return super().message_new(msg_dict, custom_values=valores)

    def action_vincular(self):
        """Muda a conversa inteira para o histórico do pedido escolhido."""
        for avulso in self:
            if not avulso.order_id:
                raise UserError(_("Escolha o pedido antes de vincular."))
            pedido = avulso.order_id
            pedido._sac_recebe_conversa(avulso)
            avulso.state = 'vinculado'
            avulso.message_post(
                body=_("Conversa levada para o pedido %s por %s.",
                       pedido.numero or pedido.display_name,
                       self.env.user.name),
                message_type='comment', subtype_xmlid='mail.mt_note')
        if len(self) == 1:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'olist.order',
                'res_id': self.order_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return True

    def action_dar_baixa(self):
        """Atendido sem pedido (dono, 16/12/2026): sai da fila "Por
        vincular" sem ir para o lixo. Serve em lote, pela lista."""
        abertos = self.filtered(lambda a: a.state == 'novo')
        abertos.write({'state': 'baixado', 'baixa_por': self.env.uid,
                       'baixa_em': fields.Datetime.now()})
        return True

    def _message_post_after_hook(self, message, msg_vals):
        res = super()._message_post_after_hook(message, msg_vals)
        mt_comment = self.env.ref('mail.mt_comment', raise_if_not_found=False)
        da_casa = self.env['olist.order']._sac_e_da_casa(message.author_id)
        if (message.message_type == 'comment' and da_casa and mt_comment
                and message.subtype_id == mt_comment):
            # Respondeu ao cliente daqui mesmo: é a baixa.
            self.filtered(lambda a: a.state == 'novo').sudo().write({
                'state': 'baixado', 'baixa_por': message.author_id.user_ids[:1].id,
                'baixa_em': fields.Datetime.now()})
        elif message.message_type == 'email' and not da_casa:
            # O cliente voltou a escrever: volta para a fila.
            self.filtered(lambda a: a.state == 'baixado').sudo(
            ).write({'state': 'novo', 'baixa_por': False, 'baixa_em': False})
        return res

    def action_descartar(self):
        self.write({'state': 'descartado'})
        return True

    def action_reabrir(self):
        self.write({'state': 'novo', 'baixa_por': False, 'baixa_em': False})
        return True
