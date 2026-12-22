# -*- coding: utf-8 -*-
"""The depot's road, through the real screen, as the depot.

The ORM tests prove the split; this one proves that someone with only
Inventory rights can open the delivery, refuse the shortage and see the
shortage order come back -- the sale side runs as superuser, and only the
screen tells whether a field it reads trips an Access Error.
"""
from odoo.tests import HttpCase, tagged

LOGIN = 'shortage_tour'


@tagged('post_install', '-at_install', 'liber_metabrasil_shortage_tour')
class TestShortageTour(HttpCase):

    def test_depot_refuses_shortage(self):
        env = self.env
        # the quote is the only call that leaves the house
        self.patch(type(env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: (None, {'error': 'offline'}))
        company = env.company
        printer = env['res.partner'].create({
            'name': "Meta Brasil (tour)", 'company_type': 'company'})
        company.write({'metabrasil_enabled': True,
                       'metabrasil_partner_id': printer.id,
                       'metabrasil_simulate_orders': True})
        env['res.users'].with_context(no_reset_password=True).create({
            'name': "Depósito do Tour", 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, env.ref('stock.group_stock_user').id)],
        })
        customer = env['res.partner'].create({
            'name': "Livraria do Tour", 'street': "Rua D, 40",
            'street2': "Centro", 'zip': '01001-000', 'city': "São Paulo"})
        book = env['product.product'].create({
            'name': "Livro do Tour", 'type': 'consu', 'is_storable': True,
            'seller_ids': [(0, 0, {'partner_id': printer.id, 'price': 9.0})]})
        warehouse = env['stock.warehouse'].search(
            [('company_id', '=', company.id)], limit=1)
        env['stock.quant']._update_available_quantity(
            book, warehouse.lot_stock_id, 2)
        so = env['sale.order'].create({
            'partner_id': customer.id,
            'order_line': [(0, 0, {'product_id': book.id,
                                   'product_uom_qty': 5})]})
        so.action_confirm()
        picking = so.picking_ids
        picking.action_assign()
        # the depot ships what it has; Odoo keeps the rest as a backorder
        picking.move_ids.picked = True
        picking._action_done()
        backorder = so.picking_ids - picking

        self.start_tour(
            "/odoo/action-stock.action_picking_tree_all/%d" % backorder.id,
            "liber_shortage_tour", login=LOGIN)

        self.assertEqual(backorder.state, 'cancel')
        self.assertEqual(picking.move_ids.quantity, 2)
        shortage = env['sale.order'].search([('shortage_origin_id', '=', so.id)])
        self.assertEqual(shortage.order_line.product_uom_qty, 3)
