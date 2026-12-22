# -*- coding: utf-8 -*-
"""Cliente VIP: uma compra especial paga, uma vez, basta."""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVip(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist VIP", 'company_id': cls.env.company.id,
            'token': "TOKEN-VP", 'read_only': True, 'stock_reserve': 0})
        cls.cliente = cls.env['res.partner'].create({'name': "Cliente VIP"})

    def _pedido(self, olist_id, valor, situacao="Aprovado", partner=None):
        return self.env['olist.order'].create({
            'account_id': self.account.id, 'olist_id': olist_id,
            'numero': olist_id, 'situacao': situacao, 'valor': valor,
            'partner_id': (partner or self.cliente).id,
            'data_pedido': '2026-12-01'})

    def test_compra_especial_paga_faz_vip_e_o_filtro_acha(self):
        self.assertFalse(self.cliente.olist_vip)
        self._pedido('VP-1', 650.0)
        self.assertTrue(self.cliente.olist_vip)
        achados = self.env['res.partner'].search([('olist_vip', '=', True)])
        self.assertIn(self.cliente, achados)

    def test_varias_compras_pequenas_nao_fazem_vip(self):
        """A régua é UMA compra, não a soma: 3 x 300 não é VIP."""
        for i in range(3):
            self._pedido('VP-S%d' % i, 300.0)
        self.assertFalse(self.cliente.olist_vip)

    def test_carrinho_em_aberto_e_cancelado_nao_fazem_vip(self):
        aberto = self._pedido('VP-2', 900.0, situacao="Em aberto")
        self.assertFalse(self.cliente.olist_vip, "ainda não pagou")
        aberto.situacao = "Aprovado"
        self.assertTrue(self.cliente.olist_vip, "pagou: virou VIP")
        aberto.situacao = "Cancelado"
        self.assertFalse(self.cliente.olist_vip, "a compra foi cancelada")

    def test_a_regua_e_o_limite_da_conta(self):
        self._pedido('VP-3', 650.0)
        self.account.monitor_valor_especial = 1000.0
        self.assertFalse(self.cliente.olist_vip,
                         "o limite subiu e o VIP não acompanhou")

    def test_vip_de_um_nao_contamina_o_outro(self):
        outro = self.env['res.partner'].create({'name': "Cliente Comum"})
        self._pedido('VP-4', 800.0)
        self._pedido('VP-5', 80.0, partner=outro)
        self.assertFalse(outro.olist_vip)

    def test_clientes_vip_mora_no_sac(self):
        vip = self.env.ref('liber_olist_monitor.menu_partner_vip')
        sac = self.env.ref('liber_olist_monitor.menu_olist_sac')
        self.assertEqual(vip.parent_id, sac)
        self.assertEqual(sac.parent_id,
                         self.env.ref('liber_olist.menu_olist_root'))
        acomp = self.env.ref('liber_olist_monitor.menu_olist_monitor')
        self.assertEqual(acomp.parent_id, sac)
        self.assertLess(acomp.sequence, vip.sequence,
                        "o Acompanhamento vem primeiro na gaveta")
        self.assertEqual(vip.action.context,
                         "{'search_default_olist_vip': 1}")

    def test_vip_e_por_empresa(self):
        """VIP numa empresa não aparece para quem está só em outra."""
        empresas = self.env['res.company'].search([], order='id')
        if len(empresas) < 2:
            self.skipTest("o banco de teste tem uma empresa só")
        outra = (empresas - self.env.company)[0]
        self._pedido('VP-M1', 900.0)
        self.assertEqual(self.cliente.olist_vip_company_ids,
                         self.env.company)
        Partner = self.env['res.partner']
        aqui = self.cliente.with_context(
            allowed_company_ids=self.env.company.ids)
        la = self.cliente.with_context(allowed_company_ids=outra.ids)
        self.assertTrue(aqui.olist_vip)
        self.assertFalse(la.olist_vip, "o VIP vazou para a outra empresa")
        dominio = [('olist_vip', '=', True), ('id', '=', self.cliente.id)]
        self.assertTrue(Partner.with_context(
            allowed_company_ids=self.env.company.ids).search(dominio))
        self.assertFalse(Partner.with_context(
            allowed_company_ids=outra.ids).search(dominio),
            "o filtro VIP da outra empresa achou o cliente desta")
        # Quem está nas duas vê o VIP de qualquer uma delas.
        self.assertTrue(self.cliente.with_context(
            allowed_company_ids=[outra.id, self.env.company.id]).olist_vip)
        # E o "não VIP" é o complemento, na empresa certa.
        self.assertTrue(Partner.with_context(
            allowed_company_ids=outra.ids).search(
                [('olist_vip', '=', False), ('id', '=', self.cliente.id)]))

    def test_vip_em_duas_empresas(self):
        empresas = self.env['res.company'].search([], order='id')
        if len(empresas) < 2:
            self.skipTest("o banco de teste tem uma empresa só")
        outra = (empresas - self.env.company)[0]
        conta_b = self.env['olist.account'].create({
            'name': "Olist VIP B", 'company_id': outra.id,
            'token': "TOKEN-VB", 'read_only': True, 'stock_reserve': 0})
        self._pedido('VP-M2', 700.0)
        self.env['olist.order'].create({
            'account_id': conta_b.id, 'olist_id': 'VP-M3',
            'numero': 'VP-M3', 'situacao': "Aprovado", 'valor': 800.0,
            'partner_id': self.cliente.id, 'data_pedido': '2026-12-01'})
        self.assertEqual(self.cliente.olist_vip_company_ids,
                         self.env.company | outra)
