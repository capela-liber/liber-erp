# -*- coding: utf-8 -*-
from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model_create_multi
    def create(self, vals_list):
        """O caixa de feira nasce com a NFC-e que a feira decidiu.

        É no nascimento porque ninguém abre caixa de feira à mão: ele sai da
        ficha, um por operador, e o que não vier marcado daqui não será
        marcado por ninguém -- foi assim que a USP de 2026 vendeu sem cupom.
        """
        for vals in vals_list:
            if not vals.get('fair_id') or 'nfce_enabled' in vals:
                continue
            feira = self.env['event.fair'].sudo().browse(vals['fair_id'])
            if not feira.nfce_enabled:
                continue
            vals['nfce_enabled'] = True
            operacao = feira.company_id._fair_nfce_operacao()
            if operacao and not vals.get('nfce_operacao_id'):
                vals['nfce_operacao_id'] = operacao.id
        return super().create(vals_list)
