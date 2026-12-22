# -*- coding: utf-8 -*-
"""Cada caixa de feira tem a sua gaveta, e a gaveta abre.

Escrito depois do primeiro caixa da n-1 (30/10/2026), que recusou abrir com
"Você precisa de uma conta de perdas e lucros em seu diário de caixa". Os
caixas da Edlab abriam porque NENHUM tinha Dinheiro: o PDV só o dava ao
primeiro caixa da empresa. Ver `models/res_company.py`.
"""
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .test_caixa_da_feira import TestCaixaDaFeira


@tagged('post_install', '-at_install', 'liber_fairs_pos')
class TestDinheiroDoCaixa(TestCaixaDaFeira):

    def _dinheiro(self, config):
        return config.payment_method_ids.filtered('is_cash_count')

    def test_the_register_opens_with_a_drawer(self):
        """O caminho do botão "Abrir caixa registradora", com controle de caixa."""
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        dinheiro = self._dinheiro(config)
        self.assertEqual(len(dinheiro), 1)
        self.assertTrue(config.cash_control)
        diario = dinheiro.journal_id
        self.assertEqual(diario.default_account_id,
                         self.company.fair_cash_account_id)
        self.assertEqual(
            diario.profit_account_id,
            self.company.default_cash_difference_income_account_id)
        self.assertEqual(
            diario.loss_account_id,
            self.company.default_cash_difference_expense_account_id)
        self.assertEqual(
            diario.suspense_account_id,
            self.company.account_journal_suspense_account_id,
            "Sem transitória o dinheiro contado não vira extrato")
        self.assertEqual(config.journal_id.default_account_id,
                         self.company.fair_income_account_id)
        # É aqui que o caixa da n-1 parava.
        config._check_before_creating_new_session()

    def _gavetas(self):
        return self.env['pos.payment.method'].search([
            ('fair_drawer', '=', True), ('company_id', '=', self.company.id)])

    def _voltar(self, fair):
        dia = fair.day_ids[0]
        dia.action_fill()
        dia.line_ids.qty_counted = 10
        dia.action_close()
        self._despachar_de_volta(fair.with_context(fair_early_closing=True).action_return())

    def test_every_register_open_at_once_gets_its_own_drawer(self):
        """O segundo caixa da empresa também tem Dinheiro -- e não cria conta."""
        uma = self._feira_na_praca()
        self._operadores(uma, 'Marta', 'Joana')
        uma.action_open_pos()
        outra = self._feira_na_praca()
        self._operadores(outra, 'Ana')
        outra.action_open_pos()
        caixas = (uma | outra).pos_config_ids
        self.assertEqual(len(caixas), 3)
        gavetas = caixas.mapped(self._dinheiro)
        self.assertEqual(len(gavetas), 3, "Caixa sem gaveta, ou gaveta dividida")
        self.assertTrue(all(gavetas.mapped('fair_drawer')))
        self.assertEqual(len(gavetas.journal_id), 3)
        self.assertEqual(gavetas.journal_id.default_account_id,
                         self.company.fair_cash_account_id)
        self.assertEqual(
            sorted(gavetas.journal_id.with_context(lang='en_US')
                   .mapped('name')),
            ['Fair cash 01', 'Fair cash 02', 'Fair cash 03'])

    def test_a_drawer_born_without_language_is_named_in_every_language(self):
        # A gaveta criada por script (sem idioma) aparecia "Cash" em português.
        self.env['res.lang']._activate_lang('pt_BR')
        # Nenhuma gaveta livre: obriga a nascer uma nova.
        self.company._fair_drawers().active = False
        gaveta = self.company.with_context(lang='en_US')._fair_free_drawer()
        self.assertTrue(gaveta.fair_drawer)
        self.assertEqual(gaveta.with_context(lang='en_US').name, 'Cash')
        self.assertEqual(gaveta.with_context(lang='pt_BR').name, 'Dinheiro')
        self.assertTrue(gaveta.journal_id.with_context(
            lang='pt_BR').name.startswith('Dinheiro de feira'))

    def test_the_next_fair_reuses_the_drawer(self):
        """O efeito colateral que não se quer: um diário por caixa que existiu."""
        uma = self._feira_na_praca()
        self._operadores(uma, 'Marta')
        uma.action_open_pos()
        gaveta = self._dinheiro(uma.pos_config_id)
        self._voltar(uma)
        self.assertFalse(uma.with_context(
            active_test=False).pos_config_id.payment_method_ids.filtered(
                'is_cash_count'), "O caixa arquivado devolve a gaveta")

        outra = self._feira_na_praca()
        self._operadores(outra, 'Joana')
        outra.action_open_pos()
        self.assertEqual(self._dinheiro(outra.pos_config_id), gaveta)
        self.assertEqual(len(self._gavetas()), 1, "Diário novo sem precisar")
        outra.pos_config_id._check_before_creating_new_session()

    def test_a_reopened_register_takes_a_free_drawer(self):
        """Caixa reativado volta com gaveta -- não com a que outro está usando."""
        uma = self._feira_na_praca()
        self._operadores(uma, 'Marta')
        uma.action_open_pos()
        config = uma.pos_config_id
        gaveta = self._dinheiro(config)
        # O que o retorno deixa: gaveta devolvida, caixa arquivado.
        config.payment_method_ids = [(3, gaveta.id)]
        config.active = False
        outra = self._feira_na_praca()
        self._operadores(outra, 'Joana')
        outra.action_open_pos()
        self.assertEqual(self._dinheiro(outra.pos_config_id), gaveta)

        uma.action_open_pos()
        self.assertTrue(config.active)
        nova = self._dinheiro(config)
        self.assertTrue(nova)
        self.assertNotEqual(nova, gaveta)
        self.assertEqual(len(self._gavetas()), 2)

    def test_the_other_methods_are_the_ones_chosen(self):
        """Cartão é o escolhido, e não o primeiro diário de banco do núcleo."""
        banco = self.env['account.journal'].search([
            ('type', '=', 'bank'), ('company_id', '=', self.company.id)],
            limit=1)
        maquininha = self.env['pos.payment.method'].create({
            'name': 'Maquininha', 'journal_id': banco.id,
            'company_id': self.company.id})
        self.company.fair_payment_method_ids = maquininha
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        self.assertEqual(config.payment_method_ids - self._dinheiro(config),
                         maquininha)

    def test_without_the_setup_the_register_is_not_created(self):
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        self.company.default_cash_difference_expense_account_id = False
        with self.assertRaisesRegex(UserError, 'Cash shortage account'):
            fair.action_open_pos()
        self.assertFalse(fair.with_context(
            active_test=False).pos_config_ids)

    def test_cash_is_not_an_other_method(self):
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        with self.assertRaises(ValidationError):
            self.company.fair_payment_method_ids = self._dinheiro(
                fair.pos_config_id)

    def test_saving_the_settings_fixes_the_register_born_before(self):
        """O caixa do Tales: nasceu antes da configuração, sem as contas.

        Só o vazio se preenche; conta escolhida à mão no diário fica.
        """
        uma = self._feira_na_praca()
        self._operadores(uma, 'Marta')
        uma.action_open_pos()
        outra = self._feira_na_praca()
        self._operadores(outra, 'Joana')
        outra.action_open_pos()
        velho = self._dinheiro(uma.pos_config_id).journal_id
        velho.write({'profit_account_id': False, 'loss_account_id': False})
        escolhida = self.env['account.account'].create({
            'code': 'FEIRA09', 'name': 'Falta escolhida à mão',
            'account_type': 'expense',
            'company_ids': [(6, 0, [self.company.id])]})
        mexido = self._dinheiro(outra.pos_config_id).journal_id
        mexido.loss_account_id = escolhida
        with self.assertRaises(Exception):
            uma.pos_config_id._check_before_creating_new_session()

        self.env['res.config.settings'].create({}).execute()

        self.assertEqual(
            velho.profit_account_id,
            self.company.default_cash_difference_income_account_id)
        self.assertEqual(
            velho.loss_account_id,
            self.company.default_cash_difference_expense_account_id)
        self.assertEqual(mexido.loss_account_id, escolhida)
        uma.pos_config_id._check_before_creating_new_session()

    def test_saving_the_settings_leaves_drawer_01_ready(self):
        """A gaveta 01 existe antes da primeira feira -- uma só, por empresa."""
        self._gavetas().unlink()
        self.env['res.config.settings'].create({}).execute()
        gavetas = self._gavetas()
        self.assertEqual(len(gavetas), 1)
        self.assertEqual(gavetas.journal_id.with_context(lang='en_US').name,
                         'Fair cash 01')
        self.env['res.config.settings'].create({}).execute()
        self.assertEqual(self._gavetas(), gavetas, "Salvar de novo não cria outra")
        acao = self.env['res.config.settings'].create(
            {}).action_fair_drawers()
        self.assertEqual(self.env['account.journal'].search(acao['domain']),
                         gavetas.journal_id)

        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        self.assertEqual(self._dinheiro(fair.pos_config_id), gavetas,
                         "O primeiro caixa usa a gaveta que já estava pronta")

    def test_without_the_setup_saving_creates_no_drawer(self):
        self._gavetas().unlink()
        self.company.fair_cash_account_id = False
        self.env['res.config.settings'].create({}).execute()
        self.assertFalse(self._gavetas())

    def test_without_the_receivable_the_register_is_not_created(self):
        """O tropeço do staging (03/11): o fechamento sem conta a receber."""
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        self.company.account_default_pos_receivable_account_id = False
        with self.assertRaisesRegex(UserError, 'Register receivable account'):
            fair.action_open_pos()

    def test_the_register_born_with_holes_closes_after_saving(self):
        """EV/2026/00004: gaveta sem transitória, vendas sem receita.

        O caixa nasceu antes da configuração completa: o diário da gaveta
        sem transitória, o diário de vendas sem conta, e o livro sem receita
        na categoria. Salvar as Definições preenche o vazio, e a volta da
        feira fecha a sessão com a venda em dinheiro.
        """
        fair = self._feira_na_praca(10)
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        gaveta = self._dinheiro(config).journal_id
        gaveta.suspense_account_id = False
        config.journal_id.default_account_id = False
        self.livro.property_account_income_id = False
        self.livro.categ_id.property_account_income_categ_id = False
        # O último recurso do produto no 19; na n-1 ele também é vazio.
        self.company.income_account_id = False

        self.env['res.config.settings'].create({}).execute()

        self.assertEqual(gaveta.suspense_account_id,
                         self.company.account_journal_suspense_account_id)
        self.assertEqual(config.journal_id.default_account_id,
                         self.company.fair_income_account_id)
        sessao, _pedido = self._venda(fair, 2)
        dia = fair.day_ids[0]
        dia.action_fill()
        dia.line_ids.qty_counted = dia.line_ids.qty_expected
        dia.action_close()
        sessao.cash_register_balance_end_real = \
            sessao.cash_register_balance_end
        fair.with_context(fair_early_closing=True).action_return()
        self.assertEqual(sessao.state, 'closed')
        receita = sessao.move_id.line_ids.filtered(
            lambda l: l.account_id == self.company.fair_income_account_id)
        self.assertAlmostEqual(sum(receita.mapped('credit')), 80.0)

    def test_saving_does_not_replace_a_chosen_transit_account(self):
        """Só o vazio se preenche: transitória escolhida à mão fica."""
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        gaveta = self._dinheiro(fair.pos_config_id).journal_id
        escolhida = self.env['account.account'].create({
            'code': 'FEIRA19', 'name': 'Transitória escolhida',
            'account_type': 'asset_current',
            'company_ids': [(6, 0, [self.company.id])]})
        gaveta.suspense_account_id = escolhida
        self.env['res.config.settings'].create({}).execute()
        self.assertEqual(gaveta.suspense_account_id, escolhida)

    # --- Cartão e PIX pela InfinitePay (17/11/2026) -----------------------
    def _gateway(self):
        """Cartão e PIX no MESMO diário de banco, como a InfinitePay."""
        conta = self.env['account.account'].create({
            'code': 'FEIRA07', 'name': 'Gateway: InfinitePay',
            'account_type': 'asset_cash',
            'company_ids': [(6, 0, [self.company.id])]})
        diario = self.env['account.journal'].create({
            'name': 'InfinitePay', 'code': 'INFT', 'type': 'bank',
            'company_id': self.company.id, 'default_account_id': conta.id})
        Metodo = self.env['pos.payment.method']
        cartao, pix = (Metodo.create({
            'name': nome, 'journal_id': diario.id,
            'company_id': self.company.id,
            'outstanding_account_id': conta.id}) for nome in ('Cartão', 'PIX'))
        return conta, cartao, pix

    def test_card_and_pix_share_the_gateway_and_the_register_closes(self):
        """Dinheiro, Cartão e PIX no mesmo caixa; a venda fecha no gateway."""
        conta, cartao, pix = self._gateway()
        self.company.fair_payment_method_ids = cartao | pix
        fair = self._feira_na_praca(10)
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        self.assertEqual(config.payment_method_ids - self._dinheiro(config),
                         cartao | pix)
        config._check_before_creating_new_session()
        sessao = self.env['pos.session'].create({
            'config_id': config.id, 'user_id': self.env.user.id})
        sessao.action_pos_session_open()
        pedido = self.env['pos.order'].create({
            'company_id': self.company.id, 'session_id': sessao.id,
            'amount_tax': 0.0, 'amount_total': 80.0, 'amount_paid': 80.0,
            'amount_return': 0.0, 'state': 'paid',
            'lines': [(0, 0, {
                'product_id': self.livro.id, 'qty': 2, 'price_unit': 40.0,
                'price_subtotal': 80.0, 'price_subtotal_incl': 80.0})],
        })
        for metodo in (cartao, pix):
            self.env['pos.payment'].create({
                'pos_order_id': pedido.id, 'payment_method_id': metodo.id,
                'amount': 40.0, 'session_id': sessao.id})
        pedido._create_order_picking()
        dia = fair.day_ids[0]
        dia.action_fill()
        dia.line_ids.qty_counted = dia.line_ids.qty_expected
        dia.action_close()
        sessao.cash_register_balance_end_real = \
            sessao.cash_register_balance_end
        fair.with_context(fair_early_closing=True).action_return()
        self.assertEqual(sessao.state, 'closed')
        no_gateway = self.env['account.move.line'].search([
            ('account_id', '=', conta.id), ('parent_state', '=', 'posted')])
        self.assertAlmostEqual(sum(no_gateway.mapped('debit')), 80.0)

    def test_a_method_chosen_later_reaches_the_open_register(self):
        """A Feira do ABC: caixa com sessão aberta ganha o PIX na hora."""
        _conta, cartao, pix = self._gateway()
        self.company.fair_payment_method_ids = cartao
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        sessao = self.env['pos.session'].create({
            'config_id': config.id, 'user_id': self.env.user.id})
        sessao.action_pos_session_open()

        self.env['res.config.settings'].create({
            'fair_payment_method_ids': [(6, 0, (cartao | pix).ids)],
        }).execute()

        self.assertIn(pix, config.payment_method_ids)
        self.assertIn(cartao, config.payment_method_ids)
        self.assertEqual(len(self._dinheiro(config)), 1)
        # com controle de caixa a sessão nasce em 'opening_control': aberta
        self.assertNotEqual(sessao.state, 'closed')

    def test_taking_a_method_out_leaves_the_register_alone(self):
        """Só acrescenta: tirar da empresa não tira do caixa em uso."""
        _conta, cartao, pix = self._gateway()
        self.company.fair_payment_method_ids = cartao | pix
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        self.company.fair_payment_method_ids = cartao
        self.assertIn(pix, fair.pos_config_id.payment_method_ids)

    def test_the_archived_register_gets_the_new_method_when_reopened(self):
        """Caixa arquivado não muda; reaberto, vem com as formas de hoje."""
        _conta, cartao, pix = self._gateway()
        self.company.fair_payment_method_ids = cartao
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        # O que o retorno deixa: gaveta devolvida, caixa arquivado.
        config.payment_method_ids = [(3, self._dinheiro(config).id)]
        config.active = False
        self.company.fair_payment_method_ids = cartao | pix
        self.assertNotIn(pix, config.payment_method_ids)
        fair.action_open_pos()
        self.assertTrue(config.active)
        self.assertIn(pix, config.payment_method_ids)
        self.assertEqual(len(self._dinheiro(config)), 1)

    def test_cash_still_cannot_be_an_other_method(self):
        """O erro: a gaveta não vira "outra forma" nem pelo caminho novo."""
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        with self.assertRaises(ValidationError):
            self.env['res.config.settings'].create({
                'fair_payment_method_ids': [
                    (6, 0, self._dinheiro(fair.pos_config_id).ids)],
            }).execute()

    def test_the_register_does_not_get_a_second_card(self):
        """Caixa que já tem um Cartão de outro diário ganha só o PIX."""
        _conta, cartao, pix = self._gateway()
        banco = self.env['account.journal'].search([
            ('type', '=', 'bank'), ('company_id', '=', self.company.id),
            ('id', '!=', cartao.journal_id.id)], limit=1)
        antigo = self.env['pos.payment.method'].create({
            'name': 'Cartão', 'journal_id': banco.id,
            'company_id': self.company.id})
        self.company.fair_payment_method_ids = antigo
        fair = self._feira_na_praca()
        self._operadores(fair, 'Marta')
        fair.action_open_pos()
        config = fair.pos_config_id
        self.company.fair_payment_method_ids = cartao | pix
        self.assertIn(pix, config.payment_method_ids)
        self.assertIn(antigo, config.payment_method_ids)
        self.assertNotIn(cartao, config.payment_method_ids)
