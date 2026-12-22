# -*- coding: utf-8 -*-
"""O frete grátis não é desconto dos livros (20/11/2026).

Há loja que manda o frete grátis como frete E desconto do mesmo valor. Um
pedido assim: 334,80 de livros, 1.211,37 de frete, 1.211,37 de
desconto, total 334,80. Rateado nos livros, o desconto deixava as linhas do
Relatório negativas e a venda a 100% -- e a nota diz 334,80.
"""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFreteGratisNaoEDesconto(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist Frete", 'company_id': cls.env.company.id,
            'token': "TOKEN-F", 'read_only': True})
        cls.livros = cls.env['product.product'].create([
            {'name': "Livro F%s" % i, 'barcode': "97865515900%s" % i,
             'type': 'consu', 'list_price': 50.0} for i in range(4)])
        cls.parceiro = cls.env['res.partner'].create({'name': "Leitora"})

    def _pedido(self, olist_id, frete, desconto, precos):
        return self.env['olist.order'].create({
            'account_id': self.account.id, 'valor': sum(precos),
            'olist_id': olist_id, 'numero': olist_id, 'situacao': "Faturado",
            'data_pedido': '2026-11-19', 'valor_frete': frete,
            'valor_desconto': desconto,
            'line_ids': [(0, 0, {
                'codigo': livro.barcode, 'descricao': livro.name,
                'product_id': livro.id, 'quantidade': 1,
                'valor_unitario': preco})
                for livro, preco in zip(self.livros, precos)]})

    def _venda(self, pedido):
        venda = self.env['sale.order'].create({
            'partner_id': self.parceiro.id,
            'order_line': [(0, 0, l._sale_line_vals()) for l in pedido.line_ids]})
        pedido.sale_order_id = venda
        return venda

    def test_the_order_2934_keeps_the_books_at_full_price(self):
        pedido = self._pedido('F1', 1211.37, 1211.37, [89.90, 99.90, 76.0, 69.0])
        self.assertFalse(pedido.line_ids.filtered(lambda l: l.valor_liquido < 0),
                         "nenhuma linha do Relatório pode ficar negativa")
        self.assertAlmostEqual(sum(pedido.line_ids.mapped('valor_desconto')), 0, 2)
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_liquido')), 334.80, 2)
        venda = self._venda(pedido)
        self.assertEqual(set(venda.order_line.mapped('discount')), {0.0})
        self.assertAlmostEqual(venda.amount_untaxed, 334.80, 2,
                               "o Painel tem de mostrar o que a nota diz")

    def test_a_coupon_different_from_the_freight_is_still_a_book_discount(self):
        # Frete pago (15) e cupom no livro (10): o desconto é da mercadoria.
        pedido = self._pedido('F2', 15.0, 10.0, [60.0, 40.0])
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_desconto')), 10.0, 2)
        self.assertEqual(
            set(self._venda(pedido).order_line.mapped('discount')), {10.0})

    def test_a_discount_without_freight_is_still_a_book_discount(self):
        # Frete zero e desconto zero não podem casar como "frete grátis", nem
        # desconto com frete zero deixar de valer.
        pedido = self._pedido('F3', 0.0, 20.0, [100.0])
        self.assertAlmostEqual(pedido.line_ids.valor_liquido, 80.0, 2)
        self.assertEqual(pedido._desconto_de_mercadoria(), 20.0)

    def test_the_migration_fixes_the_past_and_only_once(self):
        pedido = self._pedido('F4', 1211.37, 1211.37, [89.90, 99.90])
        venda = self._venda(pedido)
        # Como o prod ficou até esta versão: linha negativa e pedido a 100%.
        self.env.cr.execute(
            "UPDATE olist_order_line SET valor_desconto = valor_total * 3, "
            "valor_liquido = -valor_total * 2 WHERE order_id = %s", [pedido.id])
        pedido.line_ids.invalidate_recordset()
        venda.order_line.write({'discount': 100.0})
        cupom = self._pedido('F5', 15.0, 10.0, [100.0])
        venda_cupom = self._venda(cupom)

        migracao = self._migracao()
        migracao.migrate(self.env.cr, '19.0.16.12.0')
        self.env.invalidate_all()

        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_liquido')), 189.80, 2)
        self.assertEqual(set(venda.order_line.mapped('discount')), {0.0})
        self.assertEqual(venda_cupom.order_line.discount, 10.0,
                         "o pedido com cupom não pode ser tocado")
        self.assertFalse(pedido._acertar_desconto_no_pedido(),
                         "rodar de novo não pode mexer em nada")

    def _migracao(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from odoo.modules.module import get_module_path
        caminho = (get_module_path('liber_olist')
                   + '/migrations/19.0.16.13.0/post-migrate.py')
        spec = spec_from_file_location('olist_migracao_frete', caminho)
        modulo = module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo
