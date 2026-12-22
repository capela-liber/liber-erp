# -*- coding: utf-8 -*-
"""Quem manda imprimir (18/12/2026).

Confirmar o PO da Meta Brasil é mandar imprimir. A régua: o PO é do Compras
(Financeiro/Assistente); o Comercial/Gerente confirma o de dropship, que nasce
da venda -- e o faz do próprio pedido de venda, sem o app Compras. Ter
"Compras: Usuário" por outro motivo (Logística, Jurídico...) já não basta.
"""
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .test_metabrasil import TestMetabrasil, _mock_api

PRINT = 'liber_metabrasil.group_metabrasil_print'
DROPSHIP = 'liber_metabrasil.group_metabrasil_print_dropship'
OK = {('POST', '/pedidos'): (200, {'codigoEncomenda': 'MB-1'})}


@tagged('post_install', '-at_install')
class TestQuemMandaImprimir(TestMetabrasil):
    # herda só o cenário (impressora, cliente, livro, _sale, _purchase);
    # os testes do pai já rodam lá
    locals().update({n: None for n in dir(TestMetabrasil) if n.startswith('test_')})

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        base = 'base.group_user,purchase.group_purchase_user,sales_team.group_sale_salesman_all_leads'
        # o Compras real (Financeiro/Assistente) também opera estoque: o dropship
        # ligado à venda grava a referência de estoque ao confirmar
        cls.compras = new_test_user(
            cls.env, 'mb_compras',
            groups=base + ',stock.group_stock_user,' + PRINT)
        cls.outro_comprador = new_test_user(cls.env, 'mb_outro', groups=base)
        cls.vendedora = new_test_user(
            cls.env, 'mb_vendas',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads,' + DROPSHIP)

    def _confirmar(self, po, user):
        _, fake = _mock_api(OK)
        with patch.object(self.api_cls, '_request', fake):
            po.with_user(user).button_confirm()

    def test_compras_confirma_os_dois(self):
        pod = self._purchase()
        drop = self._purchase(sale=self._sale(), dest=self.customer)
        self._confirmar(pod, self.compras)
        self._confirmar(drop, self.compras)
        self.assertEqual((pod.state, drop.state), ('purchase', 'purchase'))

    def test_quem_so_tem_compras_usuario_nao_manda_imprimir(self):
        pod = self._purchase()
        with self.assertRaises(AccessError):
            self._confirmar(pod, self.outro_comprador)
        self.assertFalse(pod.metabrasil_sent)

    def test_po_de_outro_fornecedor_nao_muda(self):
        outro = self.env['res.partner'].create({'name': 'Gráfica Offset'})
        po = self.env['purchase.order'].create({
            'partner_id': outro.id,
            'order_line': [(0, 0, {'product_id': self.book.id,
                                   'product_qty': 1, 'price_unit': 5.0})]})
        po.with_user(self.outro_comprador).button_confirm()
        self.assertEqual(po.state, 'purchase')

    def test_vendedora_confirma_o_dropship_pela_venda(self):
        sale = self._sale()
        drop = self._purchase(sale=sale, dest=self.customer)
        sale_v = sale.with_user(self.vendedora)
        self.assertTrue(sale_v.metabrasil_dropship_to_confirm)
        _, fake = _mock_api(OK)
        with patch.object(self.api_cls, '_request', fake):
            sale_v.action_metabrasil_confirm_dropship()
        self.assertEqual(drop.state, 'purchase')
        self.assertTrue(drop.metabrasil_sent)

    def test_dropship_nao_abre_o_pod_do_deposito(self):
        pod = self._purchase()
        vend = new_test_user(
            self.env, 'mb_vendas_compras',
            groups='base.group_user,purchase.group_purchase_user,' + DROPSHIP)
        with self.assertRaises(AccessError):
            self._confirmar(pod, vend)

    def test_vendedor_sem_o_grupo_nao_confirma_pela_venda(self):
        sale = self._sale()
        self._purchase(sale=sale, dest=self.customer)
        vendedor = new_test_user(
            self.env, 'mb_vendedor',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads')
        with self.assertRaises(AccessError):
            sale.with_user(vendedor).action_metabrasil_confirm_dropship()

    def test_sudo_passa(self):
        """O liber_metabrasil_shortage confirma o dropship da falta com sudo."""
        drop = self._purchase(sale=self._sale(), dest=self.customer)
        _, fake = _mock_api(OK)
        with patch.object(self.api_cls, '_request', fake):
            drop.with_user(self.outro_comprador).sudo().button_confirm()
        self.assertEqual(drop.state, 'purchase')

    def test_ponte_com_os_papeis(self):
        if not self.env.ref('liber_roles.group_direcao', raise_if_not_found=False):
            self.skipTest('liber_roles não instalado')
        def u(login, papel):
            return new_test_user(self.env, login, groups='liber_roles.' + papel)
        self.assertTrue(u('mb_fin', 'group_financeiro_assistente').has_group(PRINT))
        com = u('mb_com', 'group_comercial_gerente')
        self.assertTrue(com.has_group(DROPSHIP))
        self.assertFalse(com.has_group(PRINT))
        self.assertTrue(u('mb_dir', 'group_direcao').has_group(PRINT))
        for papel in ('group_logistica_gerente', 'group_juridico_gerente',
                      'group_editorial_assistente', 'group_marketing_gerente'):
            self.assertFalse(u('mb_' + papel, papel).has_group(DROPSHIP), papel)
