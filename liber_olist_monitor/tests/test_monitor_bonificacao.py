# -*- coding: utf-8 -*-
"""A bonificação sai por uma BON/ pendurada na ficha, não num pedido de venda.

Caso real (prod, 12/12/2026): o pedido 622 do Olist, bonificação B03983, com
a BON/2026/00117 validada em setembro, aparecia como CRÍTICO — o monitor só
procurava entregas pelo pedido de venda. Eram 45 assim.
"""
from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.liber_olist.tests.test_orders import TestOlistOrders


@tagged('post_install', '-at_install')
class TestMonitorBonificacao(TestOlistOrders):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.com_bonus = 'bonus_id' in cls.env['olist.order']._fields
        if cls.com_bonus:
            cls.env.company.olist_bonus_reason_id = cls.env.ref(
                'liber_olist_bonus.reason_marketplace')

    def _bonificacao(self):
        self._pull()
        pedido = self._pedido('1')
        self._detalhe(pedido)
        pedido.valor = 0.0
        pedido._import_to_odoo()
        # O Olist simulado devolve o pedido já "Entregue"; o caso que importa
        # é o do Olist que NÃO confirma.
        pedido.write({'situacao': 'Enviado', 'data_entrega': False})
        return pedido

    @freeze_time('2026-12-12')
    def test_bonificacao_despachada_nao_e_critica(self):
        if not self.com_bonus:
            self.skipTest("liber_olist_bonus não está instalado")
        pedido = self._bonificacao()
        ficha = pedido.bonus_id
        self.assertTrue(ficha.picking_id, "a ficha não soltou a BON/")
        self.assertFalse(pedido.sale_order_id)
        for move in ficha.picking_id.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        if ficha.picking_id.state != 'done':
            ficha.picking_id.button_validate()
        self.assertEqual(ficha.picking_id.state, 'done')
        self.assertEqual(pedido.monitor_etapa, 'saiu',
                         "a BON/ validada é a prova de que o livro saiu")
        self.assertEqual(pedido.monitor_gravidade, '5_sem_confirmacao')
        self.assertFalse(pedido.monitor_em_andamento)

        ficha.write({'state': 'arrived', 'arrived_date': '2026-12-11'})
        self.assertEqual(pedido.monitor_etapa, 'entregue',
                         "o 'chegou' da ficha vale como entrega confirmada")
        self.assertEqual(pedido.monitor_gravidade, '6_encerrado')

    @freeze_time('2026-12-12')
    def test_bonificacao_perdida_e_critica(self):
        if not self.com_bonus:
            self.skipTest("liber_olist_bonus não está instalado")
        pedido = self._bonificacao()
        pedido.bonus_id.state = 'lost'
        self.assertEqual(pedido.monitor_etapa, 'nao_entregue')
        self.assertEqual(pedido.monitor_gravidade, '1_critico')
