# -*- coding: utf-8 -*-
"""Tempos de atendimento: a visão que mede nota, saída e entrega por lugar."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTempos(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist Tempos", 'company_id': cls.env.company.id,
            'token': "TOKEN-TP", 'read_only': True, 'stock_reserve': 0})

    def _pedido(self, olist_id, cidade, **vals):
        dados = {
            'account_id': self.account.id, 'olist_id': olist_id,
            'numero': olist_id, 'situacao': "Aprovado", 'valor': 50.0,
            'entrega_cidade': cidade, 'entrega_uf': "SP",
            'data_pedido': '2026-12-01'}
        dados.update(vals)
        pedido = self.env['olist.order'].create(dados)
        self.env.flush_all()
        return pedido

    def _tempo(self, pedido):
        self.env.flush_all()
        self.env['olist.order.tempo'].invalidate_model()
        return self.env['olist.order.tempo'].search(
            [('order_id', '=', pedido.id)])

    def test_dias_ate_a_nota_e_a_entrega(self):
        pedido = self._pedido('TP-1', "São Paulo",
                              data_faturamento='2026-12-03',
                              data_entrega='2026-12-08')
        tempo = self._tempo(pedido)
        self.assertEqual(len(tempo), 1)
        self.assertEqual(tempo.dias_nota, 2.0)
        self.assertEqual(tempo.dias_entrega, 7.0)
        self.assertTrue(tempo.tem_nota)
        self.assertFalse(tempo.saiu, "não há entrega validada no Odoo")

    def test_capital_com_acento_e_caixa_e_interior(self):
        """A cidade vem digitada pelo cliente: acento e caixa não importam."""
        for i, (cidade, esperado) in enumerate([
                ("São Paulo", 'capital'), ("  BRASÍLIA ", 'capital'),
                ("belem", 'capital'), ("Campinas", 'interior'),
                ("São Paulo do Potengi", 'interior')]):
            tempo = self._tempo(self._pedido('TP-C%d' % i, cidade))
            self.assertEqual(tempo.tipo_cidade, esperado, cidade)

    def test_pedido_sem_nota_fica_fora_da_media(self):
        """O vazio é NULL, não zero: a média não pode contar o que não há."""
        a = self._pedido('TP-2', "Recife", data_faturamento='2026-12-05')
        b = self._pedido('TP-3', "Recife")
        self.env.flush_all()
        grupos = self.env['olist.order.tempo']._read_group(
            [('order_id', 'in', (a | b).ids)], [],
            ['dias_nota:avg', 'pedidos:sum'])
        self.assertEqual(grupos[0][1], 2,
                         "a medida Pedidos conta os dois, com e sem nota")
        self.assertEqual(grupos[0][0], 4.0,
                         "o pedido sem nota entrou na média como zero")

    def test_em_aberto_cancelado_e_bonificacao_nao_entram(self):
        aberto = self._pedido('TP-4', "Natal", situacao="Em aberto")
        cancelado = self._pedido('TP-5', "Natal", situacao="Cancelado")
        brinde = self._pedido('TP-6', "Natal", valor=0.0)
        self.assertTrue(brinde.e_bonificacao)
        for pedido in (aberto, cancelado, brinde):
            self.assertFalse(self._tempo(pedido), pedido.numero)

    def test_a_visao_e_somente_leitura(self):
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Leitor dos Tempos", 'login': 'tempos_leitor',
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        pedido = self._pedido('TP-7', "Curitiba")
        tempo = self._tempo(pedido).with_user(usuario)
        self.assertEqual(tempo.cidade, "Curitiba")
        with self.assertRaises(AccessError):
            tempo.write({'cidade': "Outra"})

    def test_tempos_mora_debaixo_de_relatorio(self):
        relatorio = self.env.ref('liber_olist.menu_olist_dashboard')
        tempos = self.env.ref('liber_olist_monitor.menu_olist_order_tempo')
        painel = self.env.ref(
            'liber_olist_monitor.menu_olist_relatorio_painel')
        self.assertEqual(tempos.parent_id, relatorio)
        self.assertEqual(painel.parent_id, relatorio)
        self.assertEqual(painel.action, relatorio.action,
                         "o painel que Relatório abria ficou sem porta")

    def test_tempos_respeita_a_empresa(self):
        """Quem está numa empresa não vê os tempos da conta de outra."""
        empresas = self.env['res.company'].search([], order='id')
        if len(empresas) < 2:
            self.skipTest("o banco de teste tem uma empresa só")
        outra = (empresas - self.env.company)[0]
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Leitor de Outra Empresa", 'login': 'tempos_outra',
                'company_id': outra.id,
                'company_ids': [(6, 0, [outra.id])],
                'group_ids': [(4, self.env.ref('base.group_user').id)]})
        pedido = self._pedido('TP-8', "Manaus")
        self.assertEqual(pedido.company_id, self.env.company)
        self.assertTrue(self._tempo(pedido), "a linha existe na visão")
        Tempo = self.env['olist.order.tempo'].with_user(usuario)
        self.assertFalse(
            Tempo.with_company(outra).search([('order_id', '=', pedido.id)]),
            "a outra empresa enxergou o pedido desta")
        do_grupo = Tempo.with_company(outra)._read_group(
            [('order_id', '=', pedido.id)], [], ['pedidos:sum'])
        self.assertFalse(do_grupo[0][0],
                         "o total da tabela somou pedido de outra empresa")

    # -- a releitura da entrega ----------------------------------------
    @freeze_time('2026-12-12 12:00:00')
    def test_entregue_sem_data_entra_na_fila_de_releitura(self):
        """Caso do prod: "Entregue" na situação, sem data — detalhe velho."""
        velho = '2026-12-01 12:00:00'
        alvo = self._pedido('TP-R1', "Recife", situacao="Entregue",
                            detalhe_lido_em=velho)
        com_data = self._pedido('TP-R2', "Recife", situacao="Entregue",
                                detalhe_lido_em=velho,
                                data_entrega='2026-12-05')
        lido_ontem = self._pedido('TP-R3', "Recife", situacao="Entregue",
                                  detalhe_lido_em='2026-12-11 12:00:00')
        antigo = self._pedido('TP-R4', "Recife", situacao="Entregue",
                              detalhe_lido_em=velho,
                              data_pedido='2026-08-01')
        sem_sair = self._pedido('TP-R5', "Recife", situacao="Aprovado",
                                detalhe_lido_em=velho)
        n = self.env['olist.order']._monitor_enfileira_releitura()
        self.assertEqual(n, 1)
        self.assertTrue(alvo.detalhe_pendente)
        self.assertFalse(com_data.detalhe_pendente, "já tem a data")
        self.assertFalse(lido_ontem.detalhe_pendente,
                         "relido há menos de 3 dias: não gasta cota de novo")
        self.assertFalse(antigo.detalhe_pendente, "fora da janela da conta")
        self.assertFalse(sem_sair.detalhe_pendente, "nem saiu da casa")

    @freeze_time('2026-12-12 12:00:00')
    def test_janela_zero_desliga_a_releitura(self):
        self.account.monitor_reler_dias = 0
        alvo = self._pedido('TP-R6', "Recife", situacao="Entregue",
                            detalhe_lido_em='2026-12-01 12:00:00')
        self.assertEqual(
            self.env['olist.order']._monitor_enfileira_releitura(), 0)
        self.assertFalse(alvo.detalhe_pendente)

    def test_janela_negativa_e_recusada(self):
        with self.assertRaises(ValidationError):
            self.account.monitor_reler_dias = -1

    def test_a_releitura_traz_a_data_e_a_media_aparece(self):
        """O Olist (simulado: é chamada externa) devolve a data no detalhe."""
        pedido = self._pedido('TP-R7', "São Paulo", situacao="Enviado",
                              detalhe_pendente=True)
        self.assertFalse(self._tempo(pedido).entregue)
        resposta = {'situacao': "Entregue", 'data_entrega': "06/12/2026",
                    'data_envio': "02/12/2026",
                    'cliente': {'nome': "Comprador"}}
        with patch('odoo.addons.liber_olist.models.olist_order.olist_client'
                   '.get_pedido', return_value=resposta):
            self.assertTrue(pedido._read_detail())
        self.assertFalse(pedido.detalhe_pendente)
        tempo = self._tempo(pedido)
        self.assertTrue(tempo.entregue)
        self.assertEqual(tempo.dias_entrega, 5.0)
        self.assertEqual(pedido.monitor_etapa, 'entregue')
