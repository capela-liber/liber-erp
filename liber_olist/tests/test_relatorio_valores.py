# -*- coding: utf-8 -*-
"""O Relatório separa bruto, desconto e líquido (23/08/2026).

A medida antiga era só quantidade × unitário — o BRUTO. O comercial bate meta
pelo que de fato faturou, e o desconto do Olist (cupom, brinde, promoção) some
nessa conta. O Olist dá o desconto no PEDIDO e não diz de qual livro ele saiu:
o rateio pelo peso de cada linha mantém o total exato por dia, canal e mês —
livro a livro é a melhor aproximação que o dado permite, e o campo diz isso.
"""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestValoresDoRelatorio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist Relatório", 'company_id': cls.env.company.id,
            'token': "TOKEN-R", 'read_only': True})

    def _pedido(self, olist_id, desconto, itens, frete=0.0):
        return self.env['olist.order'].create({
            'account_id': self.account.id, 'valor': 100.0, 'olist_id': olist_id,
            'numero': olist_id, 'situacao': "Aprovado",
            'data_pedido': '2026-08-19', 'valor_desconto': desconto,
            'valor_frete': frete,
            'line_ids': [(0, 0, {'codigo': c, 'descricao': c,
                                 'quantidade': q, 'valor_unitario': v})
                         for c, q, v in itens]})

    def test_the_discount_is_split_by_what_each_line_weighs(self):
        # O pedido 1032 do prod, com os números dele: 367,60 de mercadoria,
        # 49,00 de desconto (uma ecobag de brinde).
        pedido = self._pedido('R1', 49.0, [
            ('9788595820650', 1, 49.0),      # a ecobag
            ('9788595820651', 1, 318.60),    # o resto do carrinho
        ])
        ecobag, resto = pedido.line_ids
        self.assertAlmostEqual(ecobag.valor_total, 49.0, 2)
        self.assertAlmostEqual(resto.valor_total, 318.60, 2)
        # 49 rateado: 49/367,60 para a ecobag, o complemento para o resto.
        self.assertAlmostEqual(ecobag.valor_desconto, 49 * 49 / 367.60, 2)
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_desconto')), 49.0, 2)
        # O que importa para a meta: o líquido soma o que o pedido faturou.
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_liquido')), 367.60 - 49.0, 2)

    def test_without_discount_gross_and_net_agree(self):
        pedido = self._pedido('R2', 0.0, [('9788595820652', 2, 40.0)])
        linha = pedido.line_ids
        self.assertAlmostEqual(linha.valor_total, 80.0, 2)
        self.assertAlmostEqual(linha.valor_desconto, 0.0, 2)
        self.assertAlmostEqual(linha.valor_liquido, 80.0, 2)

    def test_a_free_order_does_not_divide_by_zero(self):
        # Brinde integral: mercadoria a zero e desconto declarado. Sem bruto
        # não há proporção — o rateio se cala em vez de estourar no import.
        pedido = self._pedido('R3', 10.0, [('9788595820653', 1, 0.0)])
        linha = pedido.line_ids
        self.assertEqual(linha.valor_total, 0.0)
        self.assertEqual(linha.valor_desconto, 0.0)
        self.assertEqual(linha.valor_liquido, 0.0)

    def test_the_discount_follows_a_line_that_changes(self):
        # O espelho REFLETE: reler o detalhe reescreve as linhas, e o rateio
        # tem de acompanhar — o depends cobre as irmãs, não só a própria.
        pedido = self._pedido('R4', 30.0, [('9788595820654', 1, 100.0)])
        pedido.write({'line_ids': [(0, 0, {
            'codigo': '9788595820655', 'descricao': "segundo",
            'quantidade': 1, 'valor_unitario': 200.0})]})
        primeira, segunda = pedido.line_ids
        self.assertAlmostEqual(primeira.valor_desconto, 10.0, 2)
        self.assertAlmostEqual(segunda.valor_desconto, 20.0, 2)

    # --- O frete como medida (19/12/2026) -----------------------------------

    def test_freight_is_split_by_weight_and_stays_out_of_net(self):
        # 30 de frete num carrinho de 100 + 200: 10 e 20, somando os 30.
        pedido = self._pedido('F1', 0.0, [
            ('9788595820660', 1, 100.0), ('9788595820661', 1, 200.0),
        ], frete=30.0)
        primeira, segunda = pedido.line_ids
        self.assertAlmostEqual(primeira.valor_frete, 10.0, 2)
        self.assertAlmostEqual(segunda.valor_frete, 20.0, 2)
        # O líquido continua mercadoria: o frete é medida à parte.
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_liquido')), 300.0, 2)

    def test_free_shipping_counts_no_freight(self):
        # O site manda frete grátis como frete e desconto iguais (pedido
        # 2934): o comprador não pagou frete, e a medida não pode inventá-lo.
        pedido = self._pedido('F2', 1211.37, [('9788595820662', 1, 334.80)],
                              frete=1211.37)
        self.assertEqual(pedido.line_ids.valor_frete, 0.0)
        self.assertAlmostEqual(pedido.line_ids.valor_liquido, 334.80, 2)

    def test_a_coupon_does_not_cancel_paid_freight(self):
        # Desconto DIFERENTE do frete: cupom no livro, frete pago inteiro.
        pedido = self._pedido('F3', 5.0, [('9788595820663', 1, 50.0)],
                              frete=18.0)
        self.assertAlmostEqual(pedido.line_ids.valor_frete, 18.0, 2)

    def test_a_free_gift_with_freight_splits_it_evenly(self):
        # Brinde integral com frete pago: sem bruto não há peso, e o frete se
        # divide igual em vez de sumir do total do dia.
        pedido = self._pedido('F4', 0.0, [
            ('9788595820664', 1, 0.0), ('9788595820665', 1, 0.0),
        ], frete=12.0)
        self.assertEqual(pedido.line_ids.mapped('valor_frete'), [6.0, 6.0])

    def test_total_paid_is_net_plus_freight_and_matches_the_order(self):
        # Cupom de 30 em 100 + 200, frete de 18: o comprador pagou 288, e
        # cada linha leva a sua parte do líquido e do frete.
        pedido = self._pedido('F5', 30.0, [
            ('9788595820666', 1, 100.0), ('9788595820667', 1, 200.0),
        ], frete=18.0)
        primeira, segunda = pedido.line_ids
        self.assertAlmostEqual(primeira.valor_pago, 90.0 + 6.0, 2)
        self.assertAlmostEqual(segunda.valor_pago, 180.0 + 12.0, 2)
        self.assertAlmostEqual(
            sum(pedido.line_ids.mapped('valor_pago')), 288.0, 2)

    def test_free_shipping_total_paid_is_the_books(self):
        pedido = self._pedido('F6', 1211.37, [('9788595820668', 1, 334.80)],
                              frete=1211.37)
        self.assertAlmostEqual(pedido.line_ids.valor_pago, 334.80, 2)

    def test_discount_percent_on_a_line(self):
        pedido = self._pedido('P1', 30.0, [('9788595820670', 1, 200.0)])
        self.assertAlmostEqual(pedido.line_ids.desconto_pct, 15.0, 2)

    def test_discount_percent_of_a_group_is_weighted_not_averaged(self):
        # R$ 20 com 50% e R$ 500 com 5%: a média simples daria 27,5%; o
        # grupo deu 10 + 25 = 35 sobre 520 de bruto, 6,73%.
        self._pedido('P2', 10.0, [('9788595820671', 1, 20.0)])
        self._pedido('P3', 25.0, [('9788595820672', 1, 500.0)])
        Linha = self.env['olist.order.line']
        dominio = [('order_id.olist_id', 'in', ['P2', 'P3'])]
        [(pct, desc, bruto)] = Linha._read_group(
            dominio, [], ['desconto_pct:avg', 'valor_desconto:sum',
                          'valor_total:sum'])
        self.assertAlmostEqual(pct, 100 * 35 / 520, 2)
        self.assertAlmostEqual(desc, 35.0, 2)   # as colunas pedidas intactas
        self.assertAlmostEqual(bruto, 520.0, 2)
        # O que o pivô usa: grouping sets, com o total geral junto.
        por_pedido, geral = Linha.formatted_read_grouping_sets(
            dominio, [['order_id'], []], ['desconto_pct:avg'])
        self.assertEqual(sorted(round(g['desconto_pct:avg'], 2)
                                for g in por_pedido), [5.0, 50.0])
        self.assertAlmostEqual(geral[0]['desconto_pct:avg'], 100 * 35 / 520, 2)
        self.assertNotIn('valor_total:sum', geral[0])
        # E o do gráfico.
        [g] = Linha.formatted_read_group(dominio, [], ['desconto_pct:avg'])
        self.assertAlmostEqual(g['desconto_pct:avg'], 100 * 35 / 520, 2)

    def test_freight_is_a_measure_of_the_report(self):
        campos = self.env['olist.order.line'].fields_get(['valor_frete'])
        self.assertEqual(campos['valor_frete']['string'], "Frete")
        self.assertTrue(campos['valor_frete']['store'])

    def test_the_report_groups_by_date_not_by_day(self):
        """O padrão do Odoo: agrupa-se pela DATA, e o dia é um intervalo dela."""
        busca = self.env.ref('liber_olist.view_olist_order_line_search')
        self.assertIn("Data do pedido", busca.arch)
        self.assertNotIn('>Dia<', busca.arch)
        self.assertIn("'group_by': 'order_data'", busca.arch)
