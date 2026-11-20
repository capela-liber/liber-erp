# -*- coding: utf-8 -*-
"""As vendas e os pagamentos da praça ficam presos ao caixa (15/11/2026).

O dono, logado como atendente: "tem acesso a todos os eventos históricos da
editora na aba pagamentos". Caixa e sessão tinham regra; pedido, linha e
pagamento não. A atendente vê o próprio caixa; o supervisor, os caixas dos
eventos dele; ninguém vê a feira dos outros.
"""
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .test_caixa_da_feira import TestCaixaDaFeira


@tagged('post_install', '-at_install', 'liber_fairs_pos')
class TestVendasDaEquipe(TestCaixaDaFeira):

    def _usuario(self, nome):
        login = 'vendas_%s' % nome.lower()
        return self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': nome, 'login': login, 'password': login,
                'company_id': self.company.id,
                'company_ids': [(6, 0, [self.company.id])],
                'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})

    def _vender_no_caixa_de(self, fair, usuario):
        caixa = fair.pos_config_ids.filtered(
            lambda c: c.fair_cashier_id.user_id == usuario)
        sessao = self.env['pos.session'].create(
            {'config_id': caixa.id, 'user_id': self.env.user.id})
        sessao.action_pos_session_open()
        self._venda(fair, 1, sessao=sessao)
        return self.env['pos.order'].search([('session_id', '=', sessao.id)])

    def setUp(self):
        super().setUp()
        self.marta = self._usuario('Marta')
        self.bia = self._usuario('Bia')
        self.sergio = self._usuario('Sergio')
        self.rui = self._usuario('Rui')
        self.feira_a = self._feira_na_praca(10)
        linhas = self._operadores(self.feira_a, 'Marta', 'Bia', 'Sergio')
        linhas.filtered(lambda l: l.user_id == self.sergio).role = 'manager'
        linhas._sincronizar_acesso()
        self.feira_a.action_open_pos()
        self.feira_b = self._feira_na_praca(10)
        self._operadores(self.feira_b, 'Rui')
        self.feira_b.action_open_pos()
        self.venda_marta = self._vender_no_caixa_de(self.feira_a, self.marta)
        self.venda_bia = self._vender_no_caixa_de(self.feira_a, self.bia)
        self.venda_rui = self._vender_no_caixa_de(self.feira_b, self.rui)
        self.env.invalidate_all()
        # Sem venda, as comparações abaixo passariam vazias sem medir nada.
        for venda in (self.venda_marta, self.venda_bia, self.venda_rui):
            self.assertEqual(len(venda), 1)
            self.assertTrue(venda.payment_ids and venda.lines)

    def _ve(self, usuario, modelo):
        return self.env[modelo].with_user(usuario).search([])

    def test_a_atendente_ve_so_as_vendas_do_proprio_caixa(self):
        self.assertEqual(self._ve(self.marta, 'pos.order'), self.venda_marta)
        self.assertEqual(self._ve(self.marta, 'pos.payment').sudo(),
                         self.venda_marta.payment_ids)
        self.assertEqual(self._ve(self.marta, 'pos.order.line').sudo(),
                         self.venda_marta.lines)

    def test_o_supervisor_ve_os_caixas_do_evento_dele(self):
        self.assertEqual(self._ve(self.sergio, 'pos.order'),
                         self.venda_marta | self.venda_bia,
                         "Os caixas das colegas, e só os do evento dele")
        self.assertEqual(self._ve(self.sergio, 'pos.payment').sudo(),
                         (self.venda_marta | self.venda_bia).payment_ids)

    def test_a_venda_de_outra_feira_e_recusada(self):
        with self.assertRaises(AccessError):
            self.venda_rui.with_user(self.marta).read(['amount_total'])
        with self.assertRaises(AccessError):
            self.venda_rui.payment_ids.with_user(self.sergio).read(['amount'])
