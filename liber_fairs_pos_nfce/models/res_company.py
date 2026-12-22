# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    fair_nfce_enabled = fields.Boolean(
        string='Fair registers issue NFC-e',
        help="Every new fair starts issuing the fiscal coupon (NFC-e) at its "
             "registers. Needs the company's CSC registered at Focus. Each "
             "fair may turn it off.")
    fair_nfce_operacao_id = fields.Many2one(
        'nfe.operacao', string='NFC-e operation at fairs',
        domain="[('sentido', '=', 'saida')]",
        help="Decides CFOP, CST and the nature of the operation on the "
             "coupon of a fair register. Outside the establishment it is "
             "the 104 (CFOP 5104). Left empty, the 104 is used if it exists.")

    def _fair_nfce_operacao(self):
        """A operação do cupom de feira: a escolhida, ou a 104.

        Fora do estabelecimento a venda é 5104, não a 5102 da loja -- e a 102
        é o padrão do caixa comum. Sem a escolha e sem a 104 cadastrada,
        devolve vazio e o caixa fica com o padrão dele.
        """
        self.ensure_one()
        return self.fair_nfce_operacao_id or self.env['nfe.operacao'].search(
            [('code', '=', '104'), ('sentido', '=', 'saida')], limit=1)
