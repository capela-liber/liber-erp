# -*- coding: utf-8 -*-
"""O tour da reemissão: o perfil do balcão, na tela de verdade.

Sem admin: admin passa em tudo e não prova nada sobre quem opera o PDV.
"""
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .common import FocusFalsa

LOGIN = 'balcao_nfce_tour'


@tagged('post_install', '-at_install', 'liber_pos_nfce', 'liber_pos_nfce_tour')
class TestNfceTour(HttpCase):

    def test_reemitir_pela_tela(self):
        company = self.env.company
        company.write({
            'vat': '03004307000159', 'focus_ambiente': 'homologacao',
            'focus_token_homologacao': 'tok-teste',
            'focus_ncm_padrao': '49019900', 'focus_ref_prefix': 'TOUR'})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Balcão do Tour', 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            # Usuário interno + PDV: é quem opera o caixa. No 19 o grupo do
            # PDV não traz o interno sozinho, e sem ele a tela dá Forbidden.
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('point_of_sale.group_pos_user').id])],
        })

        caixa = self.env['account.journal'].create({
            'name': 'Gaveta do Tour', 'type': 'cash', 'code': 'GTOU',
            'company_id': company.id})
        dinheiro = self.env['pos.payment.method'].create({
            'name': 'Dinheiro do Tour', 'journal_id': caixa.id})
        config = self.env['pos.config'].create({
            'name': 'Balcão do Tour', 'nfce_enabled': True,
            'payment_method_ids': [(6, 0, [dinheiro.id])]})
        livro = self.env['product.product'].create({
            'name': 'Livro do Tour', 'type': 'consu', 'list_price': 50.0,
            'available_in_pos': True, 'taxes_id': [(6, 0, [])]})
        sessao = self.env['pos.session'].create({
            'config_id': config.id, 'user_id': self.env.user.id})
        sessao.action_pos_session_open()
        pedido = self.env['pos.order'].create({
            'company_id': company.id, 'session_id': sessao.id,
            'amount_tax': 0.0, 'amount_total': 50.0, 'amount_paid': 50.0,
            'amount_return': 0.0, 'state': 'paid',
            'nfce_status': 'falha_envio',
            'nfce_mensagem': 'Falha de rede ao falar com a Focus',
            'lines': [(0, 0, {
                'product_id': livro.id, 'qty': 1, 'price_unit': 50.0,
                'price_subtotal': 50.0, 'price_subtotal_incl': 50.0,
                'full_product_name': livro.name})],
        })
        self.env['pos.payment'].create({
            'pos_order_id': pedido.id, 'payment_method_id': dinheiro.id,
            'amount': 50.0, 'session_id': sessao.id})

        focus = FocusFalsa()
        with patch.object(type(self.env['pos.order']), '_nfce_client',
                          lambda self, ambiente=None: focus):
            self.start_tour(
                '/odoo/action-point_of_sale.action_pos_pos_form/%s' % pedido.id,
                'liber_pos_nfce_reemitir_tour', login=LOGIN)
        self.assertEqual(len(focus.emissoes), 1)
        self.assertEqual(pedido.nfce_status, 'autorizado')
