# -*- coding: utf-8 -*-
"""Compras mantém o preço de fornecedor (04/12/2026).

Quem compra é o Financeiro > Assistente. Ele precisa criar, corrigir e apagar
a linha de preço de fornecedor (`product.supplierinfo`) e chegar até a tela
sem passar por Compras > Configuração, que é do gerente.

O par que este teste segura: a porta abre para o assistente (ACL + menu) e
continua fechada para quem só alcança Compras pelo `purchase.group_purchase_user`
(os gerentes de Jurídico, Logística e Marketing). O Editorial não serve de
contraprova: ele traz `product.group_product_manager`, porque edita a ficha do
catálogo, e com isso já gravava preço de fornecedor antes desta mudança.
"""
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_roles')
class TestComprasPrecoFornecedor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        company = cls.env.company

        def user(login, group):
            return Users.create({
                'name': login, 'login': login,
                'company_id': company.id, 'company_ids': [(6, 0, [company.id])],
                'group_ids': [(4, cls.env.ref(group).id)],
            })

        cls.compras = user('compras.preco@liber.test',
                           'liber_roles.group_financeiro_assistente')
        cls.so_compras = user('so.compras.preco@liber.test',
                              'purchase.group_purchase_user')
        cls.grafica = cls.env['res.partner'].create({'name': 'Gráfica Preço'})
        cls.livro = cls.env['product.template'].create({
            'name': 'Livro com tiragem', 'type': 'consu'})
        cls.menu = cls.env.ref('purchase.menu_product_pricelist_action2_purchase')

    def _linha(self, user, **vals):
        return self.env['product.supplierinfo'].with_user(user).create(dict({
            'partner_id': self.grafica.id,
            'product_tmpl_id': self.livro.id,
            'min_qty': 50, 'price': 7.5,
        }, **vals))

    def test_compras_cria_corrige_e_apaga_o_preco(self):
        linha = self._linha(self.compras)
        linha.write({'price': 6.9})
        self.assertEqual(linha.price, 6.9)
        linha.unlink()
        self.assertFalse(linha.exists())

    def test_compras_ve_o_menu_fora_da_configuracao(self):
        visiveis = self.env['ir.ui.menu'].with_user(self.compras)._visible_menu_ids()
        self.assertIn(self.menu.id, visiveis)
        config = self.env.ref('purchase.menu_purchase_config')
        self.assertNotIn(config.id, visiveis,
                         "a porta é a lista, não a Configuração inteira")
        self.assertEqual(self.menu.parent_id,
                         self.env.ref('purchase.menu_purchase_products'),
                         "a lista mora em Compras > Produtos")

    def test_uma_lista_so(self):
        """Nenhuma outra entrada de menu abre a mesma lista."""
        acao = self.env.ref('product.product_supplierinfo_type_action')
        menus = self.env['ir.ui.menu'].search(
            [('action', '=', 'ir.actions.act_window,%d' % acao.id)])
        self.assertEqual(menus, self.menu)

    def test_quem_so_usa_compras_nao_ganha_a_porta_nem_a_escrita(self):
        visiveis = self.env['ir.ui.menu'].with_user(self.so_compras)._visible_menu_ids()
        self.assertNotIn(self.menu.id, visiveis)
        with self.assertRaises(AccessError):
            self._linha(self.so_compras)
