# -*- coding: utf-8 -*-
from odoo import fields

from odoo.addons.liber_fairs_pos.tests.common import (
    configurar_caixas_de_feira)


class FeiraComCupomMixin:
    """Uma empresa pronta para caixa de feira, e uma feira na praça."""

    @classmethod
    def _preparar_empresa(cls):
        cls.company = configurar_caixas_de_feira(cls.env, cls.env.company)
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.livro = cls.env['product.product'].create({
            'name': 'Título do Cupom', 'type': 'consu', 'is_storable': True,
            'list_price': 40.0, 'standard_price': 20.0})
        cls.env['stock.quant']._update_available_quantity(
            cls.livro, cls.warehouse.lot_stock_id, 100)
        Operacao = cls.env['nfe.operacao']
        cls.op_feira = Operacao.search(
            [('code', '=', '104'), ('sentido', '=', 'saida')], limit=1)
        cls.op_loja = Operacao.search(
            [('code', '=', '102'), ('sentido', '=', 'saida')], limit=1)

    def _feira_na_praca(self, nome='Feira do Cupom', **vals):
        fair = self.env['event.fair'].create(dict({
            'name': nome,
            'date_start': fields.Date.context_today(self.env.user),
            'date_end': fields.Date.context_today(self.env.user),
            'company_id': self.company.id,
            'line_ids': [(0, 0, {
                'product_id': self.livro.id, 'qty_planned': 10})]}, **vals))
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

    def _abrir_caixa(self, fair, nome='Operadora do Cupom'):
        contato = self.env['res.partner'].create({'name': nome})
        self.env['event.fair.cashier'].create(
            {'fair_id': fair.id, 'partner_id': contato.id})
        fair.action_open_pos()
        return fair.pos_config_id
