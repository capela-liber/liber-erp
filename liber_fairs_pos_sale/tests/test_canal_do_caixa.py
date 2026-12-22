# -*- coding: utf-8 -*-
"""O caixa da feira leva o canal de vendas da feira.

A afirmação é uma só: venda de balcão de feira aparece na Análise de Vendas
PELO CANAL da feira. Sem isso ela existe no relatório e some de todo gráfico
por canal -- foi como a Feira da USP (25-29/11/2026) ficou fora do painel.
"""
from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.liber_fairs_pos.tests.common import (
    configurar_caixas_de_feira)


@tagged('post_install', '-at_install', 'liber_fairs_pos_sale')
class TestCanalDoCaixa(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = configurar_caixas_de_feira(cls.env, cls.env.company)
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.livro = cls.env['product.product'].create({
            'name': 'Título do Canal', 'type': 'consu',
            'is_storable': True, 'list_price': 40.0, 'standard_price': 20.0,
            'taxes_id': [(6, 0, [])],
        })
        cls.env['stock.quant']._update_available_quantity(
            cls.livro, cls.warehouse.lot_stock_id, 100)
        cls.canal = cls.env['crm.team'].create({'name': 'Canal das Feiras'})
        cls.outro_canal = cls.env['crm.team'].create({'name': 'Lançamentos'})

    def _feira_com_caixa(self, canal):
        fair = self.env['event.fair'].create({
            'name': 'Feira do Canal',
            'date_start': fields.Date.context_today(self.env.user),
            'date_end': fields.Date.context_today(self.env.user),
            'company_id': self.company.id,
            'team_id': canal.id if canal else False,
            'line_ids': [(0, 0, {
                'product_id': self.livro.id, 'qty_planned': 10})]})
        fair.action_plan()
        saida = fair.action_ship()
        saida.action_assign()
        for move in saida.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        saida.button_validate()
        chegada = fair.picking_ids.filtered(
            lambda p: p.fair_operation == 'receipt' and p.state != 'done')
        chegada.action_fair_check()
        contato = self.env['res.partner'].create({'name': 'Operadora do Canal'})
        self.env['event.fair.cashier'].create(
            {'fair_id': fair.id, 'partner_id': contato.id})
        fair.action_open_pos()
        return fair

    def _venda(self, fair, qty=1):
        """Venda pelo caminho do PDV: sem dizer o canal, como o balcão faz."""
        sessao = self.env['pos.session'].search([
            ('config_id', '=', fair.pos_config_id.id),
            ('state', '!=', 'closed')], limit=1)
        if not sessao:
            sessao = self.env['pos.session'].create({
                'config_id': fair.pos_config_id.id,
                'user_id': self.env.user.id})
            sessao.action_pos_session_open()
        valores = self.env['pos.order']._complete_values_from_session(sessao, {
            'crm_team_id': False,
            'company_id': self.company.id,
            'session_id': sessao.id,
            'amount_tax': 0.0, 'amount_total': 40.0 * qty,
            'amount_paid': 40.0 * qty, 'amount_return': 0.0,
            'state': 'paid',
            'lines': [(0, 0, {
                'product_id': self.livro.id, 'qty': qty, 'price_unit': 40.0,
                'price_subtotal': 40.0 * qty,
                'price_subtotal_incl': 40.0 * qty})],
        })
        return self.env['pos.order'].create(valores)

    def _vendido_pelo_canal(self, canal):
        self.env.flush_all()
        [(total,)] = self.env['sale.report']._read_group(
            [('product_id', '=', self.livro.id), ('team_id', '=', canal.id),
             ('state', 'not in', ['draft', 'sent', 'cancel'])],
            aggregates=['price_subtotal:sum'])
        return total or 0.0

    def test_o_caixa_nasce_com_o_canal_da_feira(self):
        """Caminho feliz: caixa, venda e Análise de Vendas no mesmo canal."""
        fair = self._feira_com_caixa(self.canal)
        self.assertEqual(fair.pos_config_id.crm_team_id, self.canal)
        venda = self._venda(fair, qty=2)
        self.assertEqual(venda.crm_team_id, self.canal)
        self.assertEqual(self._vendido_pelo_canal(self.canal), 80.0)

    def test_trocar_o_canal_da_feira_leva_caixa_e_vendas(self):
        """Com o caixa ABERTO: o PDV recusaria um write no caixa, e o canal
        é rótulo de relatório -- a ficha não pode ser barrada por isso."""
        fair = self._feira_com_caixa(self.canal)
        venda = self._venda(fair)
        fair.team_id = self.outro_canal
        self.assertEqual(fair.pos_config_id.crm_team_id, self.outro_canal)
        self.assertEqual(venda.crm_team_id, self.outro_canal)
        self.assertEqual(self._vendido_pelo_canal(self.canal), 0.0)
        self.assertEqual(self._vendido_pelo_canal(self.outro_canal), 40.0)

    def test_feira_sem_canal_abre_caixa_sem_canal(self):
        """Edge: canal é cadastro do comercial; a ponte não inventa um."""
        fair = self._feira_com_caixa(False)
        self.assertFalse(fair.team_id)
        self.assertFalse(fair.pos_config_id.crm_team_id)
        self.assertFalse(self._venda(fair).crm_team_id)

    def test_a_instalacao_alcanca_o_que_ja_existia(self):
        """As feiras anteriores à ponte, inclusive com o caixa arquivado."""
        fair = self._feira_com_caixa(self.canal)
        venda = self._venda(fair)
        caixa = fair.pos_config_id
        # O estado de antes da ponte: nada carimbado, caixa de feira que já
        # voltou (arquivado).
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE pos_config SET crm_team_id = NULL, active = FALSE "
            "WHERE id = %s", [caixa.id])
        self.env.cr.execute(
            "UPDATE pos_order SET crm_team_id = NULL WHERE id = %s",
            [venda.id])
        self.env.invalidate_all()
        self.assertEqual(self._vendido_pelo_canal(self.canal), 0.0)

        self.env['event.fair']._carimbar_canal_nos_caixas()

        self.assertEqual(caixa.crm_team_id, self.canal)
        self.assertEqual(venda.crm_team_id, self.canal)
        self.assertEqual(self._vendido_pelo_canal(self.canal), 40.0)

    def test_a_instalacao_nao_sobrescreve_canal_posto_a_mao(self):
        """Erro que não pode acontecer: apagar a decisão de alguém."""
        fair = self._feira_com_caixa(self.canal)
        venda = self._venda(fair)
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE pos_order SET crm_team_id = %s WHERE id = %s",
            [self.outro_canal.id, venda.id])
        self.env.invalidate_all()
        self.env['event.fair']._carimbar_canal_nos_caixas()
        self.assertEqual(venda.crm_team_id, self.outro_canal)
