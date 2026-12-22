# -*- coding: utf-8 -*-
"""O chamado de um comprador, levado ao pedido pela tela, no perfil de quem
atende: Atendimento (usuário) + Operador do Olist. O admin não prova nada."""
from odoo.tests import HttpCase, tagged

LOGIN = 'olist_sac_support_tour'


@tagged('post_install', '-at_install', 'liber_olist_tour')
class TestSacSupportTour(HttpCase):

    def test_olist_sac_support_tour(self):
        company = self.env.company
        atendente = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Atendente", 'login': LOGIN, 'password': LOGIN,
            'email': 'atendente.tour@edlab.example.com', 'lang': 'en_US',
            'company_id': company.id, 'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id),
                          (4, self.env.ref('liber_support.group_support_user').id),
                          (4, self.env.ref('liber_olist.group_olist_operador').id)],
        })
        self.env['olist.account'].search([]).write({'active': False})
        conta = self.env['olist.account'].create({
            'name': "Olist Ponte Tour", 'company_id': company.id,
            'token': "TOKEN-PT", 'read_only': True, 'stock_reserve': 0})
        pedido = self.env['olist.order'].create({
            'account_id': conta.id, 'olist_id': 'PT-1', 'numero': "PT-1",
            'situacao': "Aprovado", 'valor': 50.0, 'data_pedido': '2026-12-10',
            'cliente_nome': "Rita", 'cliente_email': 'rita@cliente.example.com',
            'detalhe_lido_em': '2026-12-10 12:00:00'})
        # Quem atende o comercial@ é membro da equipe (a regra do
        # Atendimento só mostra os chamados das equipes de cada um).
        equipe = self.env['liber.support.team'].create({
            'name': "Comercial Tour", 'company_id': company.id,
            'member_ids': [(4, atendente.id)]})
        chamado = self.env['liber.support.ticket'].create({
            'name': "Livro PT-1 veio rasgado", 'team_id': equipe.id,
            'email_from': 'rita@cliente.example.com'})
        self.start_tour("/odoo/action-liber_support.action_support_ticket/%d"
                        % chamado.id, "olist_sac_support_tour", login=LOGIN)
        self.assertTrue(chamado.stage_id.is_closed)
        self.assertTrue(pedido.message_ids.filtered(
            lambda m: 'Atendimento' in (m.body or '')))
