# -*- coding: utf-8 -*-
"""O vigia do envio de estoque ao Olist (`cron_vigiar_estoque`).

O alerta de cron do edlab_stack só fala quando o job levanta. O estoque já
parou de subir com o cron verde (N1-Site, 11/2026), e um token vencido faria
cada livro voltar erro sem exceção nenhuma. O vigia mede o resultado - e o que
vale fixar aqui é: avisa nos três casos, avisa UMA vez, avisa quando resolve,
e conta somente-leitura não é problema.
"""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVigiaEstoque(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.cron = cls.env.ref('liber_olist.cron_olist_push_stock')
        cls.cron.active = True
        cls.conta = cls.env['olist.account'].create({
            'name': "Conta Vigiada", 'company_id': cls.env.company.id,
            'token': "TOKEN", 'read_only': False})
        cls.agora = fields.Datetime.now()
        cls.conta.stock_push_done = cls.agora - timedelta(hours=10)
        cls.conta.stock_push_ok_ultima = 100

    def setUp(self):
        super().setUp()
        self.posts = []
        if 'capela.alert' in self.env:
            Alert = type(self.env['capela.alert'])
            patcher = patch.object(
                Alert, '_post', autospec=True,
                side_effect=lambda _s, t, m, level='warning':
                self.posts.append((t, m, level)))
            patcher.start()
            self.addCleanup(patcher.stop)

    def _vigiar(self):
        self.env['olist.account'].cron_vigiar_estoque()

    def assertPostou(self, n, nivel=None):
        if 'capela.alert' not in self.env:
            return
        self.assertEqual(len(self.posts), n, self.posts)
        if nivel:
            self.assertEqual(self.posts[-1][2], nivel)

    # -- os três problemas -------------------------------------------------
    def test_saudavel_nao_avisa(self):
        self._vigiar()
        self.assertFalse(self.conta.stock_alerta)
        self.assertPostou(0)

    def test_cron_desarmado_avisa(self):
        self.cron.active = False
        self._vigiar()
        self.assertEqual(self.conta.stock_alerta, 'desarmado')
        self.assertPostou(1, 'danger')

    def test_varredura_velha_avisa(self):
        self.conta.stock_push_done = self.agora - timedelta(hours=40)
        self._vigiar()
        self.assertEqual(self.conta.stock_alerta, 'atrasado')
        self.assertPostou(1, 'danger')

    def test_conta_que_nunca_terminou_uma_varredura_avisa(self):
        # Conta nova conta a partir da criação: dois dias sem varredura é
        # problema, não "ainda não começou".
        self.conta.stock_push_done = False
        diag = self.conta._diagnostico_estoque(
            agora=self.agora + timedelta(days=2))
        self.assertEqual(diag[0], 'atrasado')

    def test_muitos_erros_avisa(self):
        self.conta.write({'stock_push_ok_ultima': 10,
                          'stock_push_erros_ultima': 90,
                          'stock_push_erro_exemplo': "X: token invalido"})
        self._vigiar()
        self.assertEqual(self.conta.stock_alerta, 'erros')
        self.assertPostou(1, 'warning')

    def test_poucos_erros_sao_do_item_nao_avisa(self):
        self.conta.write({'stock_push_ok_ultima': 500,
                          'stock_push_erros_ultima': 4})
        self._vigiar()
        self.assertFalse(self.conta.stock_alerta)

    def test_somente_leitura_nao_e_problema(self):
        self.conta.read_only = True
        self.cron.active = False
        self._vigiar()
        self.assertFalse(self.conta.stock_alerta)
        self.assertPostou(0)

    # -- uma vez por problema, e a volta ao normal -------------------------
    def test_avisa_uma_vez_so(self):
        self.cron.active = False
        self._vigiar()
        self._vigiar()
        self._vigiar()
        self.assertPostou(1)

    def test_avisa_quando_normaliza(self):
        self.cron.active = False
        self._vigiar()
        self.cron.active = True
        self._vigiar()
        self.assertFalse(self.conta.stock_alerta)
        self.assertPostou(2, 'info')

    def test_problema_que_muda_avisa_de_novo(self):
        self.cron.active = False
        self._vigiar()
        self.cron.active = True
        self.conta.stock_push_done = self.agora - timedelta(hours=40)
        self._vigiar()
        self.assertEqual(self.conta.stock_alerta, 'atrasado')
        self.assertPostou(2, 'danger')


@tagged('post_install', '-at_install')
class TestPlacarDaVarredura(TransactionCase):
    """Um livro recusado não levanta: sem placar, o erro morria no log."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.conta = cls.env['olist.account'].create({
            'name': "Conta Placar", 'company_id': cls.env.company.id,
            'token': "TOKEN", 'read_only': False})
        cls.livros = cls.env['product.template'].create([{
            'name': "Livro %s" % i, 'is_storable': True,
            'olist_produto_id': 'P%s' % i} for i in range(4)])

    def _varre(self, respostas, tempo_para=99):
        saldo = {'n': tempo_para}

        def grava_ja(processados=0, restantes=None):
            saldo['n'] -= processados
            return 9999.0 if saldo['n'] > 0 else 0.0

        fila = list(respostas)

        def envia(produto, conta):
            return fila.pop(0)

        Account = type(self.env['olist.account'])
        Template = type(self.env['product.template'])
        with patch.object(Account, '_grava_ja', side_effect=grava_ja), \
             patch.object(Template, '_push_stock_to_olist', autospec=True,
                          side_effect=envia):
            self.conta._push_all_stock(interactive=False)

    def test_varredura_completa_guarda_o_placar(self):
        self._varre([('OK', ''), ('ERR', 'token'), ('OK', ''), ('ERR', 'x')])
        self.assertEqual(self.conta.stock_push_ok_ultima, 2)
        self.assertEqual(self.conta.stock_push_erros_ultima, 2)
        self.assertIn('x', self.conta.stock_push_erro_exemplo)

    def test_o_placar_atravessa_as_passadas(self):
        self._varre([('ERR', 'a'), ('OK', '')], tempo_para=2)
        # Parou no meio: a última varredura ainda não mudou.
        self.assertEqual(self.conta.stock_push_erros_ultima, 0)
        self._varre([('ERR', 'b'), ('OK', '')])
        self.assertEqual(self.conta.stock_push_ok_ultima, 2)
        self.assertEqual(self.conta.stock_push_erros_ultima, 2)

    def test_varredura_nova_zera_a_corrida(self):
        self._varre([('ERR', 'a')] * 4)
        self._varre([('OK', '')] * 4)
        self.assertEqual(self.conta.stock_push_ok_ultima, 4)
        self.assertEqual(self.conta.stock_push_erros_ultima, 0)


@tagged('post_install', '-at_install')
class TestPushDosMudados(TransactionCase):
    """De hora em hora, só sobe o livro que se movimentou no Odoo."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.conta = cls.env['olist.account'].create({
            'name': "Conta Mudados", 'company_id': cls.env.company.id,
            'token': "TOKEN", 'read_only': False})
        Template = cls.env['product.template']
        cls.mexido, cls.parado = Template.create([
            {'name': "Livro mexido", 'is_storable': True,
             'olist_produto_id': 'M1'},
            {'name': "Livro parado", 'is_storable': True,
             'olist_produto_id': 'M2'}])
        cls.conta.stock_push_mudados_desde = fields.Datetime.now() - \
            timedelta(hours=1)
        estoque = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        cls.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': cls.mexido.product_variant_id.id,
            'location_id': estoque.id,
            'inventory_quantity': 7,
        }).action_apply_inventory()

    def setUp(self):
        super().setUp()
        self.enviados = []
        Template = type(self.env['product.template'])
        patcher = patch.object(
            Template, '_push_stock_to_olist', autospec=True,
            side_effect=lambda p, c: self.enviados.append(p.id) or ('OK', ''))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_so_sobe_o_que_mexeu(self):
        self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [self.mexido.id])

    def test_a_marca_avanca_e_nao_reenvia(self):
        self.env['olist.account'].cron_push_stock_mudados()
        self.enviados.clear()
        self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [])

    def test_somente_leitura_nao_escreve(self):
        self.conta.read_only = True
        self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [])

    def test_nao_disputa_com_a_varredura_noturna(self):
        self.conta.stock_push_cursor = self.parado.id
        self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [])

    def test_se_o_tempo_acaba_a_marca_fica(self):
        antes = self.conta.stock_push_mudados_desde
        Account = type(self.env['olist.account'])
        with patch.object(Account, '_grava_ja', return_value=0.0):
            self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [])
        self.assertEqual(self.conta.stock_push_mudados_desde, antes)


@tagged('post_install', '-at_install')
class TestBotaoEmSegundoPlano(TransactionCase):
    """O clique pede; o cron envia; a ficha mostra o progresso."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.conta = cls.env['olist.account'].create({
            'name': "Conta Botão", 'company_id': cls.env.company.id,
            'token': "TOKEN", 'read_only': False})
        cls.livros = cls.env['product.template'].create([{
            'name': "Livro %s" % i, 'is_storable': True,
            'olist_produto_id': 'B%s' % i} for i in range(3)])

    def setUp(self):
        super().setUp()
        self.enviados = []
        Template = type(self.env['product.template'])
        patcher = patch.object(
            Template, '_push_stock_to_olist', autospec=True,
            side_effect=lambda p, c: self.enviados.append(p.id) or ('OK', ''))
        patcher.start()
        self.addCleanup(patcher.stop)
        Cron = type(self.env['ir.cron'])
        trig = patch.object(Cron, '_trigger', autospec=True)
        self.trigger = trig.start()
        self.addCleanup(trig.stop)

    def _cron(self, tempo_para=99):
        saldo = {'n': tempo_para}

        def grava_ja(processados=0, restantes=None):
            saldo['n'] -= processados
            return 9999.0 if saldo['n'] > 0 else 0.0

        with patch.object(type(self.env['olist.account']), '_grava_ja',
                          side_effect=grava_ja):
            self.env['olist.account'].cron_push_stock_manual()

    def test_o_clique_nao_envia_so_pede(self):
        acao = self.conta.action_push_stock()
        self.assertEqual(self.enviados, [])
        self.assertTrue(self.conta.stock_push_manual_pedido)
        self.assertEqual(self.conta.stock_push_manual_total, 3)
        self.assertTrue(self.trigger.called)
        self.assertEqual(acao['tag'], 'display_notification')

    def test_o_cron_envia_e_fecha_o_pedido(self):
        self.conta.action_push_stock()
        self._cron()
        self.assertEqual(sorted(self.enviados), self.livros.ids)
        self.assertFalse(self.conta.stock_push_manual_pedido)
        self.assertTrue(self.conta.stock_push_manual_fim)
        self.assertEqual(self.conta.stock_push_manual_feitos, 3)

    def test_progresso_e_retomada(self):
        self.conta.action_push_stock()
        self._cron(tempo_para=2)
        self.assertEqual(self.conta.stock_push_manual_feitos, 2)
        self.assertTrue(self.conta.stock_push_manual_pedido)
        self._cron()
        self.assertEqual(sorted(self.enviados), self.livros.ids)
        self.assertFalse(self.conta.stock_push_manual_pedido)

    def test_segundo_clique_nao_recomeca(self):
        self.conta.action_push_stock()
        self._cron(tempo_para=2)
        acao = self.conta.action_push_stock()
        self.assertEqual(acao['params']['type'], 'warning')
        self.assertEqual(self.conta.stock_push_manual_feitos, 2)

    def test_somente_leitura_recusa(self):
        from odoo.exceptions import UserError
        self.conta.read_only = True
        with self.assertRaises(UserError):
            self.conta.action_push_stock()

    def test_o_de_hora_em_hora_espera_o_botao(self):
        self.conta.action_push_stock()
        self.enviados.clear()
        self.env['olist.account'].cron_push_stock_mudados()
        self.assertEqual(self.enviados, [])
