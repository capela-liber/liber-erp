# -*- coding: utf-8 -*-
"""O tour do SAC: a tela de verdade, no perfil de quem atende.

Perfil provado: funcionário com o grupo Operador do Olist — quem escreve no
pedido. O admin passaria em tudo e não provaria nada.
"""
from odoo.tests import HttpCase, tagged

LOGIN = 'olist_sac_tour'

EMAIL = """Return-Path: <carla@cliente.example.com>
To: sac@sac-tour.example.com
From: Carla <carla@cliente.example.com>
Subject: Pedido SAC-77 incompleto
Message-ID: <tour-sac-77@cliente.example.com>
Date: Tue, 15 Dec 2026 10:00:00 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"

Chegou só um livro.
"""


@tagged('post_install', '-at_install', 'liber_olist_tour')
class TestSacTour(HttpCase):

    def _usuario(self):
        company = self.env.company
        return self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Equipe do SAC", 'login': LOGIN, 'password': LOGIN,
            'email': 'sac.tour@edlab.example.com', 'lang': 'en_US',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id),
                          (4, self.env.ref(
                              'liber_olist.group_olist_operador').id)],
        })

    def test_olist_sac_kanban_tour(self):
        company = self.env.company
        self._usuario()
        dominio = self.env['mail.alias.domain'].create({
            'name': 'sac-tour.example.com',
            'company_ids': [(4, company.id)]})
        company.alias_domain_id = dominio
        self.env['olist.account'].search([]).write({'active': False})
        conta = self.env['olist.account'].create({
            'name': "Olist SAC Tour", 'company_id': company.id,
            'token': "TOKEN-ST", 'read_only': True, 'stock_reserve': 0})
        conta._sac_cria_alias_padrao()
        # Só este pedido em andamento: o quadro abre com um cartão.
        self.env['olist.order'].search([]).write({'active': False})
        pedido = self.env['olist.order'].create({
            'account_id': conta.id, 'olist_id': 'SAC-77', 'valor': 120.0,
            'numero': "SAC-77", 'situacao': "Aprovado",
            'cliente_nome': "Carla Mendes",
            'cliente_email': 'carla@cliente.example.com',
            'data_pedido': '2026-12-01',
            'detalhe_lido_em': '2026-12-01 12:00:00'})
        self.env['mail.thread'].message_process(None, EMAIL.encode())
        self.assertTrue(pedido.sac_pendente)
        self.assertEqual(pedido.monitor_gravidade, '1_critico')
        self.assertEqual(pedido.monitor_cor, 1)

        self.start_tour("/odoo", "olist_sac_kanban_tour", login=LOGIN)

        self.assertFalse(pedido.sac_pendente,
                         "a resposta enviada pela tela apaga o envelope")
        self.assertEqual(pedido.sac_previsao_dias, 2)
        self.assertTrue(
            self.env['olist.order.coluna'].search([('name', '=', "A responder")]),
            "quem atende cria a coluna no próprio quadro")

    def test_olist_sac_baixa_tour(self):
        """E-mail sem pedido atendido sem pedido: a baixa pela tela."""
        self._usuario()
        self.env['olist.sac.avulso'].search([]).write({'state': 'descartado'})
        avulso = self.env['olist.sac.avulso'].create({
            'name': "Vocês entregam em Manaus?",
            'email_from': 'marcos@cliente.example.com'})
        self.start_tour("/odoo", "olist_sac_baixa_tour", login=LOGIN)
        self.assertEqual(avulso.state, 'baixado')
        self.assertEqual(avulso.baixa_por.login, LOGIN)
