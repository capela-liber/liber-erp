# -*- coding: utf-8 -*-
"""O tour do Acompanhamento: a tela de verdade, no perfil de verdade.

Perfil provado: o funcionário comum (base.group_user), que no liber_olist só
LÊ. O admin passaria em tudo e não provaria nada.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

LOGIN = 'olist_monitor_tour'
LOGIN_TEMPOS = 'olist_tempos_tour'
LOGIN_VIP = 'olist_vip_tour'


@tagged('post_install', '-at_install', 'liber_olist_tour')
class TestAcompanhamentoTour(HttpCase):

    def test_olist_acompanhamento_tour(self):
        company = self.env.company
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Equipe do Acompanhamento",
                'login': LOGIN,
                'password': LOGIN,
                'lang': 'en_US',
                'company_id': company.id,
                'company_ids': [(6, 0, [company.id])],
                'group_ids': [(4, self.env.ref('base.group_user').id)],
            })
        self.assertTrue(usuario.exists())

        self.env['olist.account'].search([]).write({'active': False})
        account = self.env['olist.account'].create({
            'name': "Olist Monitor Tour", 'company_id': company.id,
            'token': "TOKEN-MT", 'read_only': True, 'stock_reserve': 0})
        # Só este pedido em andamento: o tour abre o primeiro grupo.
        self.env['olist.order'].search([]).write({'active': False})
        pedido = self.env['olist.order'].create({
            'account_id': account.id, 'olist_id': 'MON-900', 'valor': 750.0,
            'numero': "MON-900", 'situacao': "Aprovado",
            'cliente_nome': "Comprador do Acompanhamento",
            'data_pedido': '2026-12-01',
            'detalhe_lido_em': '2026-12-01 12:00:00'})
        self.assertEqual(pedido.monitor_etapa, 'pago_sem_nota')
        self.assertTrue(pedido.monitor_especial)
        self.assertEqual(pedido.monitor_gravidade, '1_critico')

        self.start_tour("/odoo", "olist_acompanhamento_tour", login=LOGIN)

    def test_olist_tempos_tour(self):
        company = self.env.company
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Equipe dos Tempos", 'login': LOGIN_TEMPOS,
            'password': LOGIN_TEMPOS, 'lang': 'en_US',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id)],
        })
        self.env['olist.account'].search([]).write({'active': False})
        account = self.env['olist.account'].create({
            'name': "Olist Tempos Tour", 'company_id': company.id,
            'token': "TOKEN-TT", 'read_only': True, 'stock_reserve': 0})
        hoje = fields.Date.context_today(self.env.user)
        self.env['olist.order'].create({
            'account_id': account.id, 'olist_id': 'TMP-900',
            'numero': "TMP-900", 'situacao': "Aprovado", 'valor': 80.0,
            'entrega_cidade': "São Paulo", 'entrega_uf': "SP",
            'data_pedido': hoje - timedelta(days=3),
            'data_faturamento': hoje - timedelta(days=2)})
        self.start_tour("/odoo", "olist_tempos_tour", login=LOGIN_TEMPOS)

    def test_olist_vip_tour(self):
        company = self.env.company
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Equipe do VIP", 'login': LOGIN_VIP,
            'password': LOGIN_VIP, 'lang': 'en_US',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id)],
        })
        self.env['olist.account'].search([]).write({'active': False})
        account = self.env['olist.account'].create({
            'name': "Olist VIP Tour", 'company_id': company.id,
            'token': "TOKEN-VT", 'read_only': True, 'stock_reserve': 0})
        cliente = self.env['res.partner'].create(
            {'name': "Cliente VIP do Tour"})
        self.env['olist.order'].create({
            'account_id': account.id, 'olist_id': 'VIP-900',
            'numero': "VIP-900", 'situacao': "Aprovado", 'valor': 900.0,
            'partner_id': cliente.id, 'data_pedido': '2026-12-01'})
        self.assertTrue(cliente.olist_vip)
        self.start_tour("/odoo", "olist_vip_tour", login=LOGIN_VIP)
