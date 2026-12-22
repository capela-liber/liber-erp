# -*- coding: utf-8 -*-
"""The SAC sees the dropship on the real screen, as the SAC.

Profile proven: an employee with the Olist operator group -- who answers
the customer, with no rights on sales or purchases of its own.
"""
from odoo.tests import HttpCase, tagged

from .common import QUOTE, olist_world, refuse

LOGIN = 'shortage_olist_tour'


@tagged('post_install', '-at_install', 'liber_olist_tour')
class TestShortageOlistTour(HttpCase):

    def test_sac_sees_dropship(self):
        self.patch(type(self.env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: (200, QUOTE))
        company = self.env.company
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "SAC do Dropship", 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref('base.group_user').id),
                          (4, self.env.ref('liber_olist.group_olist_operador').id)],
        })
        self.env["olist.order"].search([]).write({"active": False})
        _so, olist, _book, _shipped, backorder = olist_world(self.env)
        refuse(self.env, backorder)
        self.start_tour(
            "/odoo/action-liber_olist.action_olist_order",
            "liber_shortage_olist_tour", login=LOGIN)
