# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models import sac_rules


class OlistSacResponder(models.TransientModel):
    """Escolhe o modelo, acerta os parâmetros e abre o e-mail pronto.

    Não envia nada: termina no compositor de e-mail do Odoo, já preenchido,
    para quem responde ler e mexer antes de mandar. O modelo é ponto de
    partida, não resposta automática.
    """
    _name = 'olist.sac.responder'
    _description = "SAC do Olist: responder com modelo"

    order_id = fields.Many2one('olist.order', string="Pedido", required=True)
    template_id = fields.Many2one(
        'mail.template', string="Modelo", required=True,
        compute='_compute_template_id', store=True, readonly=False,
        domain="[('olist_sac', '=', True), ('model', '=', 'olist.order')]",
        help="Sugerido pela etapa do pedido; troque à vontade.")
    usa_previsao = fields.Boolean(related='template_id.olist_sac_previsao')
    previsao_tipo = fields.Selection([
        ('1', "1 dia útil"),
        ('2', "2 dias úteis"),
        ('n', "Outro prazo"),
    ], string="Previsão", compute='_compute_previsao_tipo', store=True,
        readonly=False)
    previsao_dias = fields.Integer(
        "Dias úteis", compute='_compute_previsao_dias', store=True,
        readonly=False)
    previsao_data = fields.Date(
        "Data prometida", compute='_compute_previsao_data', store=True,
        readonly=False,
        help="Calculada de hoje, pulando sábado e domingo. Pode ser trocada "
             "à mão — feriado, por exemplo.")
    itens_pendentes = fields.Text(related='order_id.sac_itens_pendentes')

    # O modelo que a etapa sugere: quem abre o assistente num pedido que
    # saiu parcial quase sempre vai explicar a backorder.
    MODELO_DA_ETAPA = {
        'saiu_parcial': 'liber_olist_sac.mail_template_sac_backorder',
        'pago_sem_nota': 'liber_olist_sac.mail_template_sac_atraso',
        'nota_sem_pacote': 'liber_olist_sac.mail_template_sac_atraso',
        'saiu': 'liber_olist_sac.mail_template_sac_confirmar_entrega',
    }

    @api.depends('order_id')
    def _compute_template_id(self):
        for wiz in self:
            xmlid = self.MODELO_DA_ETAPA.get(wiz.order_id.monitor_etapa)
            sugerido = xmlid and self.env.ref(xmlid, raise_if_not_found=False)
            wiz.template_id = wiz.template_id or sugerido or False

    @api.depends('order_id')
    def _compute_previsao_tipo(self):
        for wiz in self:
            dias = wiz.order_id.account_id.sac_previsao_dias
            wiz.previsao_tipo = str(dias) if dias in (1, 2) else 'n'

    @api.depends('previsao_tipo', 'order_id')
    def _compute_previsao_dias(self):
        for wiz in self:
            if wiz.previsao_tipo in ('1', '2'):
                wiz.previsao_dias = int(wiz.previsao_tipo)
            else:
                wiz.previsao_dias = (wiz.previsao_dias
                                     or wiz.order_id.account_id.sac_previsao_dias
                                     or 3)

    @api.depends('previsao_dias')
    def _compute_previsao_data(self):
        hoje = fields.Date.context_today(self)
        for wiz in self:
            wiz.previsao_data = sac_rules.soma_dias_uteis(
                hoje, wiz.previsao_dias)

    def action_abrir_email(self):
        self.ensure_one()
        pedido = self.order_id
        if self.usa_previsao:
            if self.previsao_dias < 0:
                raise UserError(_("A previsão não pode ser negativa."))
            # Gravar ANTES de montar o e-mail: o modelo lê a previsão do
            # pedido, e o pedido guarda o que foi prometido ao cliente.
            pedido.sudo().write({
                'sac_previsao_dias': self.previsao_dias,
                'sac_previsao_data': self.previsao_data,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': _("Responder ao cliente"),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_model': 'olist.order',
                'default_res_ids': pedido.ids,
                'default_composition_mode': 'comment',
                'default_template_id': self.template_id.id,
                'default_subtype_xmlid': 'mail.mt_comment',
                'default_email_layout_xmlid': 'liber_olist_sac.mail_layout_sac',
            },
        }
