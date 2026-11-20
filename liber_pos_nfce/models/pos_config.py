# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    # Desligado por padrão, e por caixa. Ligar a NFC-e é decisão fiscal: a
    # empresa precisa do CSC na SEFAZ e na Focus, e a feira de outro estado
    # pode exigir NF-e 55 em vez de cupom (Santa Catarina, COPAT 074/22).
    nfce_enabled = fields.Boolean(
        string='Emite NFC-e',
        help="Cada venda paga neste caixa sai com NFC-e (modelo 65) pela Focus "
             "NFe, na hora. Exige o CSC da empresa cadastrado na Focus.")
    nfce_operacao_id = fields.Many2one(
        'nfe.operacao', string='Operação da NFC-e',
        domain="[('sentido', '=', 'saida')]",
        default=lambda self: self._nfce_operacao_padrao(),
        help="Decide CFOP, CST e natureza da operação. Na loja é a 102 "
             "(5102, venda de mercadoria adquirida de terceiros); fora do "
             "estabelecimento, como numa feira, é a 104 (5104).")

    @api.model
    def _nfce_operacao_padrao(self):
        return self.env['nfe.operacao'].search(
            [('code', '=', '102'), ('sentido', '=', 'saida')], limit=1)
