# -*- coding: utf-8 -*-
"""O cartão do painel de movimentações diz "Pendentes", que cabe na coluna."""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPainelPendentes(TransactionCase):

    def test_rotulo_curto_no_cartao(self):
        arch = self.env['stock.picking.type'].with_context(
            lang='pt_BR').get_view(
                self.env.ref('stock.stock_picking_type_kanban').id,
                'kanban')['arch']
        self.assertIn('>Pendentes<', arch)
        self.assertNotIn('Pedidos pendentes', arch)
        self.assertNotIn('Back Orders', arch)
        # O número continua ao lado do rótulo: só o texto mudou.
        self.assertIn('count_picking_backorders', arch)
