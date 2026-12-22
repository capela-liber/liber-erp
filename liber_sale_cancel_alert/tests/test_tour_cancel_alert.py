# -*- coding: utf-8 -*-
"""Sales sees, on the real screen, a delivery cancelled by hand.

Profile proven: a salesperson -- own orders only, no stock rights."""
from odoo.tests import HttpCase, tagged

from .common import sale_world

LOGIN = 'cancel_alert_tour'


@tagged('post_install', '-at_install')
class TestCancelAlertTour(HttpCase):

    def test_sales_sees_and_dismisses(self):
        company = self.env.company
        seller = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Vendedor do Aviso", 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id),
                          (4, self.env.ref('sales_team.group_sale_salesman').id)],
        })
        so, _book, _shipped, backorder = sale_world(self.env, user=seller)
        backorder.action_cancel()
        self.start_tour("/odoo/action-sale.action_orders",
                        "liber_sale_cancel_alert_tour", login=LOGIN)
        self.assertFalse(so.delivery_cancel_pending)
