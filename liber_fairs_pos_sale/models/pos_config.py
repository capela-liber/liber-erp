# -*- coding: utf-8 -*-
from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model_create_multi
    def create(self, vals_list):
        """O caixa de feira nasce com o canal de vendas da feira.

        É no nascimento porque a venda copia o canal do caixa no momento em
        que é feita (`_complete_values_from_session`, do `pos_sale`): caixa
        sem canal produz venda sem canal, e ela some dos gráficos por canal.
        """
        for vals in vals_list:
            if vals.get('fair_id') and not vals.get('crm_team_id'):
                feira = self.env['event.fair'].sudo().browse(vals['fair_id'])
                if feira.team_id:
                    vals['crm_team_id'] = feira.team_id.id
        return super().create(vals_list)
