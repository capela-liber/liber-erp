# -*- coding: utf-8 -*-
"""Da barra do Relatório aos livros vendidos (11/11/2026).

O dono pediu: clicar na barra do gráfico e ver os livros vendidos, agrupados
por cliente — quantos livros, valor e quantos clientes. No mesmo dia virou
livro primeiro, depois o número de tickets (pedidos).

A parte de ORM (o cliente carregado na linha) é pequena e vai aqui junto. O
resto só a tela prova: o gráfico apaga `group_by` do contexto antes de abrir
a lista, então o agrupamento depende de a lista aberta ser a nossa; e as
contagens de pedidos e clientes são um componente da lista.
"""
from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged

LOGIN = 'olist_relatorio_clientes_tour'


def _conta(env, nome):
    env['olist.account'].search([]).write({'active': False})
    return env['olist.account'].create({
        'name': nome, 'company_id': env.company.id,
        'token': "TOKEN-RC", 'read_only': True})


def _pedido(env, conta, olist_id, cliente, itens):
    return env['olist.order'].create({
        'account_id': conta.id, 'olist_id': olist_id, 'numero': olist_id,
        'valor': 100.0, 'situacao': "Aprovado", 'canal': "WooCommerce",
        'cliente_nome': cliente, 'data_pedido': fields.Date.today(),
        'line_ids': [(0, 0, {'codigo': c, 'descricao': d,
                             'quantidade': q, 'valor_unitario': v})
                     for c, d, q, v in itens]})


@tagged('post_install', '-at_install')
class TestClienteNaLinha(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conta = _conta(cls.env, "Olist Clientes")

    def test_a_linha_carrega_o_cliente_e_agrupa_por_ele(self):
        _pedido(self.env, self.conta, 'RC1', "Ana", [
            ('9785555555001', "Livro A", 2, 50.0)])
        _pedido(self.env, self.conta, 'RC2', "Ana", [
            ('9785555555002', "Livro B", 1, 30.0)])
        _pedido(self.env, self.conta, 'RC3', "Bruno", [
            ('9785555555001', "Livro A", 1, 50.0)])
        grupos = self.env['olist.order.line'].formatted_read_group(
            [('order_id.account_id', '=', self.conta.id)],
            groupby=['cliente'],
            aggregates=['quantidade:sum', 'valor_liquido:sum'])
        por_cliente = {g['cliente']: g for g in grupos}
        self.assertEqual(set(por_cliente), {"Ana", "Bruno"})
        self.assertEqual(por_cliente["Ana"]['quantidade:sum'], 3)
        self.assertEqual(por_cliente["Ana"]['valor_liquido:sum'], 130.0)
        self.assertEqual(por_cliente["Bruno"]['quantidade:sum'], 1)

    def test_por_livro_conta_pedidos_e_clientes_distintos(self):
        # O que o cabeçalho de cada livro mostra: o mesmo cliente que volta
        # é UM cliente, e o mesmo livro duas vezes no pedido é UM pedido.
        _pedido(self.env, self.conta, 'RL1', "Ana", [
            ('9785555555001', "Livro A", 1, 50.0),
            ('9785555555001', "Livro A", 1, 50.0)])
        _pedido(self.env, self.conta, 'RL2', "Ana", [
            ('9785555555001', "Livro A", 1, 50.0)])
        _pedido(self.env, self.conta, 'RL3', "Bruno", [
            ('9785555555001', "Livro A", 1, 50.0)])
        [g] = self.env['olist.order.line'].formatted_read_group(
            [('order_id.account_id', '=', self.conta.id)],
            groupby=['livro'],
            aggregates=['order_id:count_distinct', 'cliente:count_distinct',
                        'quantidade:sum'])
        self.assertEqual(g['order_id:count_distinct'], 3)
        self.assertEqual(g['cliente:count_distinct'], 2)
        self.assertEqual(g['quantidade:sum'], 4)

    def test_agrupa_pela_categoria_do_produto_casado(self):
        cat = self.env['product.category'].create({'name': "Coleção do Teste"})
        livro = self.env['product.product'].create({
            'name': "Livro Categorizado", 'categ_id': cat.id})
        pedido = _pedido(self.env, self.conta, 'RK1', "Ana", [
            ('9785555555001', "Livro A", 2, 50.0),
            ('9785555555009', "Sem casar", 1, 30.0)])
        casada, solta = pedido.line_ids
        casada.product_id = livro
        self.assertEqual(casada.categoria_id, cat)
        # ISBN que não casou: sem produto, sem categoria — vai para "Nenhum".
        self.assertFalse(solta.categoria_id)
        grupos = self.env['olist.order.line'].formatted_read_group(
            [('order_id.account_id', '=', self.conta.id)],
            groupby=['categoria_id'], aggregates=['quantidade:sum'])
        por_cat = {g['categoria_id'] and g['categoria_id'][0]: g['quantidade:sum']
                   for g in grupos}
        self.assertEqual(por_cat, {cat.id: 2, False: 1})

    def test_recategorizar_o_produto_move_a_linha(self):
        # Campo armazenado: mudar a categoria na ficha tem de chegar à linha,
        # senão o Relatório continua somando no selo antigo.
        antiga = self.env['product.category'].create({'name': "Selo Antigo"})
        nova = self.env['product.category'].create({'name': "Selo Novo"})
        livro = self.env['product.product'].create({
            'name': "Livro Movido", 'categ_id': antiga.id})
        pedido = _pedido(self.env, self.conta, 'RK2', "Ana", [
            ('9785555555001', "Livro A", 1, 50.0)])
        pedido.line_ids.product_id = livro
        livro.categ_id = nova
        self.assertEqual(pedido.line_ids.categoria_id, nova)

    def test_o_nome_corrigido_no_pedido_chega_a_linha(self):
        # A releitura do detalhe reescreve o pedido; a linha é campo
        # armazenado e tem de acompanhar, senão o grupo fica com o nome velho.
        pedido = _pedido(self.env, self.conta, 'RC4', "Ana", [
            ('9785555555001', "Livro A", 1, 50.0)])
        pedido.cliente_nome = "Ana Maria"
        self.assertEqual(pedido.line_ids.cliente, "Ana Maria")

    def test_pedido_sem_nome_de_cliente_nao_quebra(self):
        # Pedido lido só pela listagem pode vir sem o nome: a linha fica sem
        # cliente e cai no grupo vazio, em vez de estourar.
        pedido = _pedido(self.env, self.conta, 'RC5', False, [
            ('9785555555001', "Livro A", 1, 50.0)])
        self.assertFalse(pedido.line_ids.cliente)

    def test_quem_so_le_o_relatorio_nao_escreve_na_linha(self):
        pedido = _pedido(self.env, self.conta, 'RC6', "Ana", [
            ('9785555555001', "Livro A", 1, 50.0)])
        leitor = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Leitor do Relatório", 'login': 'olist_leitor_rc',
                'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
            })
        linha = pedido.line_ids.with_user(leitor)
        self.assertEqual(linha.cliente, "Ana")
        with self.assertRaises(AccessError):
            linha.write({'quantidade': 9})


@tagged('post_install', '-at_install', 'liber_olist_tour')
class TestRelatorioClientesTour(HttpCase):

    def test_olist_relatorio_clientes_tour(self):
        company = self.env.company
        # Perfil comum, como no tour do Relatório: é a equipe que o abre.
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Comercial do Tour",
            'login': LOGIN,
            'password': LOGIN,
            'lang': 'en_US',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id)],
        })
        conta = _conta(self.env, "Olist Clientes Tour")
        # Tudo no MESMO dia e canal: uma barra só, e o clique não tem como
        # errar de barra. Ana compra duas vezes — tem de virar um grupo.
        _pedido(self.env, conta, 'TOUR-C1', "Ana do Tour", [
            ('9785555555001', "Livro A do Tour", 2, 50.0)])
        _pedido(self.env, conta, 'TOUR-C2', "Ana do Tour", [
            ('9785555555002', "Livro B do Tour", 1, 30.0)])
        _pedido(self.env, conta, 'TOUR-C3', "Bruno do Tour", [
            ('9785555555001', "Livro A do Tour", 1, 50.0)])
        # Livro A: 3 pedidos, 2 clientes, 4 exemplares. Livro B: 1 · 1 · 1.
        _pedido(self.env, conta, 'TOUR-C4', "Ana do Tour", [
            ('9785555555001', "Livro A do Tour", 1, 50.0)])

        self.start_tour("/odoo", "olist_relatorio_clientes_tour", login=LOGIN)
