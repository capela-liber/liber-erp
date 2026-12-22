# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    fair_nfce_enabled = fields.Boolean(
        related='company_id.fair_nfce_enabled', readonly=False)
    fair_nfce_operacao_id = fields.Many2one(
        related='company_id.fair_nfce_operacao_id', readonly=False)
