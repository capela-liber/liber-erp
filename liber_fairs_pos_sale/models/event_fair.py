# -*- coding: utf-8 -*-
from odoo import api, models


class EventFair(models.Model):
    _inherit = 'event.fair'

    def write(self, vals):
        res = super().write(vals)
        if 'team_id' in vals:
            self._levar_canal_aos_caixas()
        return res

    def _levar_canal_aos_caixas(self):
        """O canal da ficha manda: caixas e vendas da feira o acompanham.

        Por SQL de propósito. O PDV recusa `write` em caixa com sessão
        aberta, e o canal não muda nada do que o balcão faz -- é rótulo de
        relatório. Barrar a troca do canal porque há caixa vendendo seria
        punir a ficha por um detalhe do caixa.
        """
        self.env.flush_all()
        for feira in self:
            canal = feira.team_id.id or None
            self.env.cr.execute(
                "UPDATE pos_config SET crm_team_id = %s WHERE fair_id = %s",
                [canal, feira.id])
            self.env.cr.execute(
                """UPDATE pos_order o SET crm_team_id = %s
                     FROM pos_config c
                    WHERE c.id = o.config_id AND c.fair_id = %s""",
                [canal, feira.id])
        self.env['pos.config'].invalidate_model(['crm_team_id'])
        self.env['pos.order'].invalidate_model(['crm_team_id'])

    @api.model
    def _carimbar_canal_nos_caixas(self):
        """Preenche o canal ONDE ESTÁ VAZIO, em todas as feiras.

        É o que a instalação roda. Não sobrescreve: canal posto à mão num
        caixa ou numa venda antes de a ponte existir é decisão de alguém.
        Alcança caixa arquivado, que é o estado de todo caixa de feira que
        já voltou.
        """
        self.env.flush_all()
        self.env.cr.execute(
            """UPDATE pos_config c SET crm_team_id = f.team_id
                 FROM event_fair f
                WHERE f.id = c.fair_id AND f.team_id IS NOT NULL
                  AND c.crm_team_id IS NULL""")
        caixas = self.env.cr.rowcount
        self.env.cr.execute(
            """UPDATE pos_order o SET crm_team_id = c.crm_team_id
                 FROM pos_config c
                WHERE c.id = o.config_id AND c.fair_id IS NOT NULL
                  AND c.crm_team_id IS NOT NULL AND o.crm_team_id IS NULL""")
        vendas = self.env.cr.rowcount
        self.env['pos.config'].invalidate_model(['crm_team_id'])
        self.env['pos.order'].invalidate_model(['crm_team_id'])
        return caixas, vendas
