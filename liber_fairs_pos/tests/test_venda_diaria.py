# -*- coding: utf-8 -*-
"""A "Venda diária" do caixa, impressa por quem está na praça (14/11/2026).

O relatório do núcleo lê os pagamentos contábeis da sessão (só para mostrar o
dinheiro contado), e a equipe da feira não lê contabilidade -- nem deve: dar
leitura em `account.payment` abriria os pagamentos da empresa inteira. O
supervisor apertava "Venda diária" no fechamento do caixa e levava Erro de
acesso.

Agora o relatório roda como sistema para a equipe, mas só sobre sessões e
caixas que a pessoa JÁ enxerga pelas regras dela.
"""
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import configurar_caixas_de_feira


@tagged('post_install', '-at_install')
class TestVendaDiaria(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = configurar_caixas_de_feira(cls.env, cls.env.company)
        livro = cls.env['product.product'].create({
            'name': 'Livro da Venda Diária', 'type': 'consu',
            'is_storable': True, 'list_price': 40.0})
        hoje = date.today()
        cls.feiras = {}
        for nome in ('Feira da Venda Diária', 'Outra Feira'):
            fair = cls.env['event.fair'].create({
                'name': nome, 'company_id': company.id,
                'date_start': hoje, 'date_end': hoje + timedelta(days=1),
                'line_ids': [(0, 0, {'product_id': livro.id, 'qty_planned': 5})],
            })
            fair.action_plan()
            cls.feiras[nome] = fair
        cls.pessoas = {}
        fair = cls.feiras['Feira da Venda Diária']
        for login, papel in (('vd_supervisor', 'manager'),
                             ('vd_atendente', 'operator')):
            usuario = cls.env['res.users'].with_context(
                no_reset_password=True).create({
                    'name': login, 'login': login,
                    'company_id': company.id,
                    'company_ids': [(6, 0, [company.id])],
                    'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
                })
            cls.env['event.fair.cashier'].create({
                'fair_id': fair.id, 'partner_id': usuario.partner_id.id,
                'role': papel})
            cls.pessoas[papel] = usuario
        fair.action_open_pos()
        outra = cls.feiras['Outra Feira']
        cls.env['event.fair.cashier'].create({
            'fair_id': outra.id,
            'partner_id': cls.env['res.partner'].create({'name': 'Alguém'}).id})
        outra.action_open_pos()
        Sessao = cls.env['pos.session']
        cls.sessao_sup = Sessao.create({'config_id': fair.cashier_ids.filtered(
            lambda c: c.role == 'manager').pos_config_id.id})
        cls.sessao_outra = Sessao.create(
            {'config_id': outra.cashier_ids.pos_config_id.id})
        # Uma venda PAGA: sem ela o relatório nem chega a ler os pagamentos
        # contábeis, e o teste passaria com ou sem a correção.
        cls.sessao_sup.action_pos_session_open()
        metodo = cls.sessao_sup.config_id.payment_method_ids[:1]
        pedido = cls.env['pos.order'].create({
            'session_id': cls.sessao_sup.id,
            'company_id': company.id,
            'lines': [(0, 0, {
                'product_id': livro.id, 'qty': 1, 'price_unit': 40.0,
                'price_subtotal': 40.0, 'price_subtotal_incl': 40.0})],
            'amount_total': 40.0, 'amount_tax': 0.0,
            'amount_paid': 0.0, 'amount_return': 0.0,
        })
        pedido.add_payment({
            'pos_order_id': pedido.id, 'amount': 40.0,
            'payment_method_id': metodo.id})
        pedido.action_pos_order_paid()

    def _relatorio(self, usuario):
        return self.env['report.point_of_sale.report_saledetails'] \
            .with_user(usuario)

    def test_o_supervisor_imprime_a_venda_do_seu_caixa(self):
        dados = self._relatorio(self.pessoas['manager']).get_sale_details(
            session_ids=[self.sessao_sup.id])
        self.assertTrue(dados['payments'], "A venda paga aparece")
        # E o PDF sai inteiro, como no botão do fechamento.
        self.env['ir.actions.report'].with_user(self.pessoas['manager']) \
            ._render_qweb_pdf('point_of_sale.sale_details_report',
                              [self.sessao_sup.id])

    def test_o_supervisor_nao_imprime_caixa_de_outro_evento(self):
        with self.assertRaises(AccessError):
            self._relatorio(self.pessoas['manager']).get_sale_details(
                session_ids=[self.sessao_outra.id])

    def test_a_atendente_nao_imprime_o_caixa_do_supervisor(self):
        # Ela só enxerga o próprio caixa.
        with self.assertRaises(AccessError):
            self._relatorio(self.pessoas['operator']).get_sale_details(
                session_ids=[self.sessao_sup.id])

    def test_o_supervisor_fecha_o_proprio_caixa(self):
        # O passo seguinte da mesma janela: contar a gaveta e fechar. Fechar
        # gera lançamento contábil, e a equipe não tem papel de contabilidade.
        sup = self.pessoas['manager']
        sessao = self.sessao_sup.with_user(sup)
        sessao.get_closing_control_data()
        sessao.post_closing_cash_details(40.0)
        sessao.update_closing_control_state_session('Fechado na praça')
        resultado = sessao.close_session_from_ui()
        self.assertTrue(resultado.get('successful'), resultado)
        self.assertEqual(self.sessao_sup.state, 'closed')

    def test_caixa_aberto_avisa_ao_trazer_a_mesa(self):
        fair = self.feiras['Feira da Venda Diária']
        dia = fair.day_ids.sorted('date')[:1]
        aviso = dia._avisar_caixa_aberto(True)
        self.assertEqual(aviso['tag'], 'display_notification')
        self.assertTrue(aviso['params']['sticky'])
        self.assertIn(self.sessao_sup.config_id.name,
                      aviso['params']['message'])
        # Fechado o caixa, nada a avisar: o botão devolve o que devolvia.
        self.sessao_sup.post_closing_cash_details(40.0)
        self.sessao_sup.close_session_from_ui()
        self.assertIs(dia._avisar_caixa_aberto(True), True)

    def test_o_dia_mostra_o_que_o_caixa_vendeu(self):
        # Sem ninguém ter trazido a mesa: a venda de hoje já está no dia.
        fair = self.feiras['Feira da Venda Diária']
        hoje = fair.day_ids.filtered(
            lambda d: d.date == fields.Date.context_today(d))
        self.assertFalse(hoje.line_ids)
        self.assertEqual(hoje.pos_qty_day, 1)
        self.assertEqual(hoje.qty_sold, 0,
                         "O da contagem é o que saiu SEM caixa")

    def test_sem_alarme_falso_de_conta_de_receita(self):
        # Livro sem conta própria nem na categoria: a conta de receita da
        # empresa cobre, e o fechamento do caixa funciona -- não há o que avisar.
        fair = self.feiras['Feira da Venda Diária']
        livro = self.env['product.product'].create({
            'name': 'Livro sem conta', 'type': 'consu', 'is_storable': True})
        livro.categ_id.property_account_income_categ_id = False
        self.assertFalse(fair._avisar_titulos_sem_receita(livro))
        # Sem a conta da empresa, aí sim: o aviso nomeia o título.
        fair.company_id.fair_income_account_id = False
        self.assertEqual(fair._avisar_titulos_sem_receita(livro), livro)

    def test_vendas_por_dia_e_titulo(self):
        # O botão "Por título": a análise do PDV recortada nos caixas da
        # feira, com o livro vendido e a quantidade, por dia.
        fair = self.feiras['Feira da Venda Diária']
        acao = fair.action_view_sales_by_title()
        self.assertEqual(acao['res_model'], 'report.pos.order')
        self.assertEqual([t for _v, t in acao['views']],
                         ['pivot', 'graph', 'list'])
        Analise = self.env['report.pos.order'].with_user(self.pessoas['manager'])
        linhas = Analise._read_group(
            acao['domain'], ['date:day', 'product_id'], ['product_qty:sum'])
        self.assertEqual(len(linhas), 1)
        _dia, livro, qtd = linhas[0]
        self.assertEqual(livro.name, 'Livro da Venda Diária')
        self.assertEqual(qtd, 1)
        # A outra feira não entra.
        outra = self.feiras['Outra Feira'].action_view_sales_by_title()
        self.assertFalse(Analise._read_group(
            outra['domain'], ['product_id'], ['product_qty:sum']))

    def test_a_lista_de_eventos_mostra_o_total_vendido(self):
        fair = self.feiras['Feira da Venda Diária']
        lista = self.env['event.fair'].with_user(self.pessoas['manager']) \
            .get_views([(False, 'list')])['views']['list']['arch']
        self.assertIn('pos_amount_total', lista)
        self.assertEqual(fair.pos_amount_total, 40.0)

    def test_titulo_curto_nas_vendas_da_feira(self):
        # "ISBN · título…", o rótulo das planilhas da Amazon e do Olist.
        Produto = self.env['product.product']
        longo = Produto.create({
            'name': 'A miséria brasileira: Do golpe militar à crise social',
            'default_code': '9786551590016'})
        curto = Produto.create({'name': 'Teia', 'default_code': '9786551590085'})
        sem_isbn = Produto.create({'name': 'Ecobag'})
        rotulos = (longo | curto | sem_isbn).with_context(
            fair_short_title=True).mapped('display_name')
        self.assertEqual(rotulos[0], '9786551590016 · A miséria brasileira: Do golpe mi…')
        self.assertEqual(len(rotulos[0].split(' · ')[1]), 34)
        self.assertEqual(rotulos[1], '9786551590085 · Teia')
        self.assertEqual(rotulos[2], '— · Ecobag')
        # Fora da tela de vendas da feira, o nome de sempre.
        self.assertIn('crise social', longo.display_name)
        # A ação das vendas põe a chave.
        acao = self.feiras['Feira da Venda Diária'].action_view_sales_by_title()
        self.assertTrue(acao['context'].get('fair_short_title'))
