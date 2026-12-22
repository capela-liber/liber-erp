# -*- coding: utf-8 -*-
from odoo import fields, models


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    olist_sac = fields.Boolean(
        "Modelo do SAC do Olist",
        help="Aparece no assistente \"Responder com modelo\" do pedido.")
    olist_sac_previsao = fields.Boolean(
        "Pede a previsão (dias úteis)",
        help="O assistente pergunta quantos dias úteis prometer e grava a "
             "data no pedido antes de montar o e-mail. Use no texto "
             "object.sac_previsao_texto (o prazo por extenso: \"de 2 dias "
             "úteis\") e object.sac_previsao_efetiva_data.")
