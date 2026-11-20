# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # O caixa se configura nas Definições do Ponto de Venda: o núcleo do 19
    # edita o `pos.config` por campos `pos_*` relacionados, e é ali que quem
    # monta o caixa procura.
    pos_nfce_enabled = fields.Boolean(
        related='pos_config_id.nfce_enabled', readonly=False)
    pos_nfce_operacao_id = fields.Many2one(
        related='pos_config_id.nfce_operacao_id', readonly=False)
