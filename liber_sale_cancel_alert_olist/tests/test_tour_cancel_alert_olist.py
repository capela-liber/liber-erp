# -*- coding: utf-8 -*-
"""B2C sees, on the real screen, a delivery cancelled by hand.

Profile proven: an Olist operator -- answers the customer, with no rights
on sales of its own."""
from odoo.tests import HttpCase, tagged

from .common import olist_world

LOGIN = 'cancel_alert_olist_tour'


@tagged('post_install', '-at_install')
class TestCancelAlertOlistTour(HttpCase):

    def test_b2c_sees_and_dismisses(self):
        company = self.env.company
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "B2C do Aviso", 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id),
                          (4, self.env.ref('liber_olist.group_olist_operador').id)],
        })
        self.env['olist.order'].search([]).write({'active': False})
        so, olist, backorder = olist_world(self.env)
        backorder.action_cancel()
        self.start_tour("/odoo/action-liber_olist.action_olist_order",
                        "liber_cancel_alert_olist_tour", login=LOGIN)
        self.assertFalse(olist.envio_cancelado)
        self.assertTrue(so.delivery_cancel_pending)
