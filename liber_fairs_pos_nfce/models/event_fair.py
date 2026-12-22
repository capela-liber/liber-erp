# -*- coding: utf-8 -*-
from odoo import fields, models


class EventFair(models.Model):
    _inherit = 'event.fair'

    nfce_enabled = fields.Boolean(
        string='Issues NFC-e', tracking=True,
        default=lambda self: self.env.company.fair_nfce_enabled,
        help="Every sale paid at the registers of this fair leaves with a "
             "fiscal coupon (NFC-e). Turn it off for a fair in another "
             "state, where the rule may ask for an NF-e instead.")

    def write(self, vals):
        res = super().write(vals)
        if 'nfce_enabled' in vals:
            self._levar_nfce_aos_caixas()
        return res

    def _levar_nfce_aos_caixas(self):
        """A marca da ficha manda nos caixas que a feira já tem.

        Por SQL de propósito, como o canal de vendas: o PDV recusa `write`
        em caixa com sessão aberta, e esta marca não muda nada do que o
        balcão carrega -- o servidor a lê na hora de emitir o cupom. Ligar a
        NFC-e no meio de uma feira é exatamente o caso em que há caixa
        aberto, e mandar fechar doze caixas para marcar uma caixinha seria
        deixar a feira vender mais um dia sem cupom.
        """
        self.env.flush_all()
        for feira in self:
            operacao = feira.company_id._fair_nfce_operacao()
            self.env.cr.execute(
                "UPDATE pos_config SET nfce_enabled = %s WHERE fair_id = %s",
                [bool(feira.nfce_enabled), feira.id])
            if feira.nfce_enabled and operacao:
                self.env.cr.execute(
                    "UPDATE pos_config SET nfce_operacao_id = %s "
                    "WHERE fair_id = %s", [operacao.id, feira.id])
        self.env['pos.config'].invalidate_model(
            ['nfce_enabled', 'nfce_operacao_id'])
