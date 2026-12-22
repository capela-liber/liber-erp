# -*- coding: utf-8 -*-
"""Fechar a feira antes do último dia pede confirmação e motivo.

28/11/2026, 21:30, penúltimo dia da Feira da USP: o botão Retorno foi
apertado e a feira fechou -- mesa no trânsito, caixas arquivados, equipe sem
acesso. O botão virou Fechamento, vermelho, e antes da data de encerramento
só fecha pela janela que pede o motivo.
"""
from datetime import date, timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged

LOGIN = 'tour_fechamento'


class PalcoDoFechamento:

    def _livro(self):
        livro = self.env['product.product'].create({
            'name': 'Título do Fechamento', 'type': 'consu',
            'is_storable': True, 'list_price': 40.0})
        armazem = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(
            livro, armazem.lot_stock_id, 50)
        return livro

    def _feira_na_rua(self, nome, inicio, fim):
        fair = self.env['event.fair'].create({
            'name': nome, 'date_start': inicio, 'date_end': fim,
            'company_id': self.env.company.id,
            'line_ids': [(0, 0, {
                'product_id': self._livro().id, 'qty_planned': 5})]})
        fair.action_plan()
        saida = fair.action_ship()
        saida.action_assign()
        for move in saida.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        saida.button_validate()
        fair.picking_ids.filtered(
            lambda p: p.fair_operation == 'receipt'
            and p.state != 'done').action_fair_check()
        return fair


@tagged('post_install', '-at_install', 'liber_fairs')
class TestFechamentoAntesDoFim(PalcoDoFechamento, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The assertions read English messages: do not inherit the language
        # of whoever runs the suite.
        cls.env = cls.env(context=dict(cls.env.context, lang="en_US"))

    def test_no_dia_seguinte_fecha_direto(self):
        """Caminho feliz: a feira acabou ontem, não há pergunta."""
        hoje = date.today()
        fair = self._feira_na_rua('Feira que acabou ontem',
                                  hoje - timedelta(days=3),
                                  hoje - timedelta(days=1))
        self.assertFalse(fair.closing_is_early)
        fair.action_return()
        self.assertEqual(fair.state, 'returned')

    def test_no_ultimo_dia_ainda_pergunta(self):
        """Edge: o último dia é dia de venda; fechar nele é fechar no meio."""
        hoje = date.today()
        fair = self._feira_na_rua('Feira no último dia',
                                  hoje - timedelta(days=2), hoje)
        self.assertTrue(fair.closing_is_early)
        with self.assertRaisesRegex(UserError, 'before the day after'):
            fair.action_return()
        janela = self.env['event.fair.early.closing'].create(
            {'fair_id': fair.id})
        self.assertEqual(janela.days_left, 1, "Contando hoje, falta um dia")

    def test_antes_do_fim_o_botao_abre_a_janela(self):
        hoje = date.today()
        fair = self._feira_na_rua('Feira com um dia pela frente',
                                  hoje, hoje + timedelta(days=1))
        self.assertTrue(fair.closing_is_early)
        acao = fair.action_ask_early_closing()
        self.assertEqual(acao['res_model'], 'event.fair.early.closing')
        self.assertEqual(acao['target'], 'new')
        self.assertEqual(fair.state, 'shipped', "Abrir a janela não fecha nada")

    def test_antes_do_fim_o_retorno_direto_e_recusado(self):
        """Erro: a tranca é do servidor, não só do botão."""
        hoje = date.today()
        fair = self._feira_na_rua('Feira fechada por outro caminho',
                                  hoje, hoje + timedelta(days=1))
        with self.assertRaisesRegex(UserError, 'before the day after'):
            fair.action_return()
        self.assertEqual(fair.state, 'shipped')
        self.assertEqual(fair.line_ids.qty_on_shelf, 5,
                         "A mesa continua onde estava")

    def test_a_janela_nao_fecha_sem_motivo(self):
        hoje = date.today()
        fair = self._feira_na_rua('Feira sem motivo',
                                  hoje, hoje + timedelta(days=1))
        Janela = self.env['event.fair.early.closing']
        for motivo in (False, '   ', 'sim'):
            with self.assertRaises(UserError):
                Janela.create(
                    {'fair_id': fair.id, 'reason': motivo}).action_confirm()
        self.assertEqual(fair.state, 'shipped')

    def test_com_motivo_fecha_e_o_motivo_fica_no_historico(self):
        hoje = date.today()
        fair = self._feira_na_rua('Feira encerrada antes',
                                  hoje, hoje + timedelta(days=2))
        janela = self.env['event.fair.early.closing'].create({
            'fair_id': fair.id,
            'reason': 'A chuva alagou o pavilhão e a organização encerrou.'})
        self.assertEqual(janela.days_left, 3)
        janela.action_confirm()
        self.assertEqual(fair.state, 'returned')
        corpos = ' '.join(fair.message_ids.mapped('body'))
        self.assertIn('alagou o pavilhão', corpos)

    def test_o_dia_e_o_do_relogio_da_praca_e_nao_o_de_utc(self):
        """Edge: 21:30 de São Paulo já é o dia seguinte em UTC.

        Foi a hora exata do fechamento errado: 28/11 às 21:30, que em UTC é
        29/11 00:30 -- o último dia da feira. Contando em UTC, a pergunta
        "falta dia?" responderia que não, e o botão fecharia direto.
        """
        fair = self._feira_na_rua('Feira da virada',
                                  date(2026, 11, 25), date(2026, 11, 29))
        self.env.user.tz = 'America/Sao_Paulo'
        with freeze_time('2026-11-29 00:30:00'):
            fair.invalidate_recordset(['closing_is_early'])
            self.assertTrue(fair.closing_is_early,
                            "Na praça ainda é dia 28")
        # 22:00 do dia 29 em São Paulo é 01:00 do dia 30 em UTC: a feira
        # ainda está no último dia, e ainda pergunta.
        with freeze_time('2026-11-30 01:00:00'):
            fair.invalidate_recordset(['closing_is_early'])
            self.assertTrue(fair.closing_is_early,
                            "Na praça ainda é dia 29, o último")
        with freeze_time('2026-11-30 13:00:00'):
            fair.invalidate_recordset(['closing_is_early'])
            self.assertFalse(fair.closing_is_early,
                             "Dia 30 é o dia do fechamento")


@tagged('post_install', '-at_install', 'liber_fairs_tour')
class TestTourFechamento(PalcoDoFechamento, HttpCase):

    def test_o_fechamento_antes_do_fim_na_tela(self):
        hoje = date.today()
        self._feira_na_rua('Feira que Ainda Não Acabou',
                           hoje, hoje + timedelta(days=1))
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Quem Fecha a Feira', 'login': LOGIN, 'password': LOGIN,
            'lang': 'pt_BR',
            'company_id': self.env.company.id,
            'company_ids': [(6, 0, [self.env.company.id])],
            'group_ids': [(4, self.env.ref(
                'liber_fairs.group_fair_manager').id)],
        })
        self.start_tour('/odoo/action-liber_fairs.action_event_fair',
                        'fair_early_closing_tour', login=LOGIN)
