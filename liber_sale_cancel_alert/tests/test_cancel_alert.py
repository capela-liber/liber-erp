# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import sale_world


@tagged('post_install', '-at_install')
class TestCancelAlert(TransactionCase):

    def setUp(self):
        super().setUp()
        self.so, self.book, self.shipped, self.backorder = sale_world(self.env)

    def test_backorder_cancelled_by_hand_warns_sales(self):
        self.assertFalse(self.so.delivery_cancel_pending)
        self.backorder.action_cancel()
        alert = self.so.delivery_cancel_alert_ids
        self.assertEqual(len(alert), 1)
        self.assertEqual(alert.picking_id, self.backorder)
        self.assertEqual(alert.user_id, self.env.user)
        self.assertIn("4 × ", alert.summary)
        self.assertIn("Livro do Aviso", alert.summary)
        self.assertTrue(self.so.delivery_cancel_pending)
        self.assertIn(self.backorder.name, self.so.delivery_cancel_text)
        filtered = self.env['sale.order'].search(
            [('delivery_cancel_pending', '=', True)])
        self.assertIn(self.so, filtered)

    def test_validated_without_backorder_warns_sales(self):
        so, _book, _p, backorder = sale_world(self.env)
        backorder.move_ids.quantity = 1
        backorder.move_ids.picked = True
        backorder.with_context(cancel_backorder=True)._action_done()
        alert = so.delivery_cancel_alert_ids
        self.assertEqual(len(alert), 1)
        self.assertIn("3 × ", alert.summary)

    def test_validated_without_backorder_nothing_picked(self):
        so, _book, _p, backorder = sale_world(self.env)
        backorder.move_ids.quantity = 0
        backorder.with_context(cancel_backorder=True)._action_done()
        self.assertEqual(len(so.delivery_cancel_alert_ids), 1)
        self.assertIn("4 × ", so.delivery_cancel_alert_ids.summary)

    def test_full_validation_does_not_warn(self):
        so, _book, _p, backorder = sale_world(self.env)
        backorder.move_ids.quantity = 4
        backorder.move_ids.picked = True
        backorder.with_context(cancel_backorder=True)._action_done()
        self.assertFalse(so.delivery_cancel_alert_ids)

    def test_dismiss_clears_the_banner_and_leaves_a_trace(self):
        self.backorder.action_cancel()
        self.so.action_dismiss_delivery_cancel()
        self.assertFalse(self.so.delivery_cancel_pending)
        self.assertFalse(self.so.delivery_cancel_text)
        alert = self.so.delivery_cancel_alert_ids
        self.assertTrue(alert.so_dismissed)
        self.assertEqual(alert.so_dismissed_uid, self.env.user)
        self.assertIn("dismissed", self.so.message_ids[0].body)
        # dismissing twice is harmless
        self.assertTrue(self.so.action_dismiss_delivery_cancel())

    def test_cancelling_the_sale_does_not_warn(self):
        self.so._action_cancel()
        self.assertEqual(self.backorder.state, 'cancel')
        self.assertFalse(self.so.delivery_cancel_alert_ids)

    def test_sales_lowering_the_quantity_does_not_warn(self):
        self.so.order_line.product_uom_qty = 6
        self.assertFalse(self.so.delivery_cancel_alert_ids)

    def test_cancellation_with_an_owner_does_not_warn(self):
        self.backorder.move_ids.with_context(
            liber_no_cancel_alert=True)._action_cancel()
        self.assertFalse(self.so.delivery_cancel_alert_ids)

    def test_only_sales_people_read_the_warning(self):
        self.backorder.action_cancel()
        outsider = self.env['res.users'].create({
            'name': "Sem vendas", 'login': 'sem_vendas_aviso',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        alert = self.so.delivery_cancel_alert_ids
        with self.assertRaises(AccessError):
            alert.with_user(outsider).read(['summary'])
        seller = self.env['res.users'].create({
            'name': "Vendedor", 'login': 'vendedor_aviso',
            'group_ids': [(6, 0, [
                self.env.ref('sales_team.group_sale_salesman_all_leads').id])]})
        self.assertTrue(alert.with_user(seller).read(['summary']))
