# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged

from .common import olist_world


@tagged('post_install', '-at_install')
class TestCancelAlertOlist(TransactionCase):

    def setUp(self):
        super().setUp()
        self.so, self.olist, self.backorder = olist_world(self.env)

    def test_olist_order_warns_b2c(self):
        self.assertFalse(self.olist.envio_cancelado)
        self.backorder.action_cancel()
        self.assertTrue(self.olist.envio_cancelado)
        self.assertIn(self.backorder.name, self.olist.envio_cancelado_texto)
        found = self.env['olist.order'].search([('envio_cancelado', '=', True)])
        self.assertIn(self.olist, found)

    def test_sales_dismissing_keeps_the_olist_warning(self):
        self.backorder.action_cancel()
        self.so.action_dismiss_delivery_cancel()
        self.assertFalse(self.so.delivery_cancel_pending)
        self.assertTrue(self.olist.envio_cancelado)

    def test_b2c_dismissing_keeps_the_sales_warning(self):
        self.backorder.action_cancel()
        self.olist.action_dispensar_envio_cancelado()
        self.assertFalse(self.olist.envio_cancelado)
        self.assertFalse(self.olist.envio_cancelado_texto)
        self.assertTrue(self.so.delivery_cancel_pending)
        self.assertIn("dispensado", self.olist.message_ids[0].body)

    def test_olist_order_without_sale_is_quiet(self):
        self.olist.sale_order_id = False
        self.assertFalse(self.olist.envio_cancelado)
        self.assertTrue(self.olist.action_dispensar_envio_cancelado())
