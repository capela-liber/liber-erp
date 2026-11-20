# -*- coding: utf-8 -*-
from odoo import api, fields, models

FORMAS = [
    ('01', '01 - Dinheiro'),
    ('03', '03 - Cartão de crédito'),
    ('04', '04 - Cartão de débito'),
    ('17', '17 - PIX'),
    ('05', '05 - Crédito loja'),
]


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    # Como este meio de pagamento se declara no cupom. A SEFAZ não conhece
    # "InfinitePay" nem "Maquininha 2": conhece dinheiro, crédito, débito e
    # PIX. Vazio deduz -- dinheiro para o meio que conta gaveta, crédito para
    # o resto --, e a dedução é o que se corrige aqui quando estiver errada.
    nfce_forma_pagamento = fields.Selection(
        FORMAS, string='Forma na NFC-e',
        help="O código de forma de pagamento (tPag) que este meio leva ao "
             "cupom fiscal. Vazio: dinheiro se o meio conta gaveta, cartão "
             "de crédito nos outros.")

    def _is_write_forbidden(self, fields):
        """A forma na NFC-e se ajusta com o caixa aberto.

        O núcleo trava QUALQUER alteração num meio de pagamento que esteja numa
        sessão aberta, para não mudar a contabilidade de uma sessão no meio do
        caminho. Este campo não toca nela: só é lido na hora de emitir o
        cupom. Travá-lo obrigava a fechar o caixa de uma feira em andamento
        para corrigir como o PIX se declara à SEFAZ (19/11/2026, UFABC).
        """
        return super()._is_write_forbidden(set(fields) - {'nfce_forma_pagamento'})

    @api.model
    def _nfce_forma_de(self, metodo):
        if metodo.nfce_forma_pagamento:
            return metodo.nfce_forma_pagamento
        return '01' if metodo.is_cash_count else '03'
