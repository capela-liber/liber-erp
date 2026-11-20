# -*- coding: utf-8 -*-
"""O recibo do balcão, na tela do PDV: ele é o DANFE NFC-e.

O operador do caixa vende e o recibo tem de trazer chave, QR Code e
protocolo -- e não o QR do autofaturamento. Usuário de perfil PDV, não admin.
"""
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .common import AUTORIZADA, FocusFalsa

LOGIN = 'balcao_recibo_tour'

EDLAB = dict(
    AUTORIZADA,
    chave_nfe='NFe35261135288052000190650010000000029397622918',
    numero='2', protocolo='13526007977239673',
    qrcode_url='https://www.nfce.fazenda.sp.gov.br/NFCeConsultaPublica/'
               'Paginas/ConsultaQRCode.aspx?p=3526113528805200019065001',
    url_consulta_nf='https://www.nfce.fazenda.sp.gov.br/consulta',
)


@tagged('post_install', '-at_install', 'liber_pos_nfce', 'liber_pos_nfce_tour')
class TestReciboNfceTour(HttpCase):

    def test_recibo_e_o_cupom_fiscal(self):
        company = self.env.company
        company.write({
            'vat': '35288052000190', 'focus_ambiente': 'homologacao',
            'focus_token_homologacao': 'tok-teste',
            'focus_ncm_padrao': '49019900', 'focus_ref_prefix': 'RECIBO'})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Caixa do Recibo', 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('point_of_sale.group_pos_user').id])],
        })
        banco = self.env['account.journal'].create({
            'name': 'PIX do Recibo', 'type': 'bank', 'code': 'PXRC',
            'company_id': company.id})
        pix = self.env['pos.payment.method'].create({
            'name': 'PIX do Recibo', 'journal_id': banco.id,
            'nfce_forma_pagamento': '17'})
        config = self.env['pos.config'].create({
            'name': 'Balcão do Recibo', 'nfce_enabled': True,
            'payment_method_ids': [(6, 0, [pix.id])]})
        self.env['product.product'].create({
            'name': 'Livro do Recibo', 'type': 'consu', 'list_price': 1.0,
            'barcode': '9780000000019', 'available_in_pos': True,
            'taxes_id': [(6, 0, [])]})

        focus = FocusFalsa(respostas=[EDLAB])
        with patch.object(type(self.env['pos.order']), '_nfce_client',
                          lambda self, ambiente=None: focus):
            self.start_tour('/pos/ui?config_id=%d' % config.id,
                            'liber_pos_nfce_recibo_tour', login=LOGIN)
        self.assertEqual(len(focus.emissoes), 1)
        pedido = self.env['pos.order'].search(
            [('config_id', '=', config.id)], limit=1)
        self.assertEqual(pedido.nfce_status, 'autorizado')
        self.assertEqual(focus.emissoes[0][1]['formas_pagamento'][0]
                         ['forma_pagamento'], '17')
