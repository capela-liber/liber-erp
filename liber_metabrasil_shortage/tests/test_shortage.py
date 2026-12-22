# -*- coding: utf-8 -*-
"""The depot refuses a shortage: what each order looks like afterwards.

The world: 10 copies sold, 6 on the shelf. The depot refuses the 4 missing;
the delivery ships 6, the original order asks for 6, and a shortage order for
4 waits for sales -- locked to Meta Brasil dropship, which the end-to-end test
confirms all the way to a (simulated) print order.
"""
from unittest import SkipTest

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestShortage(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.printer = cls.env['res.partner'].create({
            'name': "Meta Brasil (falta)", 'company_type': 'company'})
        cls.company.write({
            'metabrasil_enabled': True,
            'metabrasil_mode': 'test',
            'metabrasil_test_api_url': 'https://api.invalid/pod-api',
            'metabrasil_access_key': 'chave',
            'metabrasil_partner_id': cls.printer.id,
            'metabrasil_simulate_orders': True,
            'metabrasil_send_status_mails': False,
            'metabrasil_auto_validate_picking': False,
        })
        cls.company.partner_id.write({
            'street': "Av. do Trabalho, 450", 'street2': "Vila Guilherme",
            'zip': '02060-000', 'city': "São Paulo"})
        cls.customer = cls.env['res.partner'].create({
            'name': "Livraria da Falta", 'street': "Rua B, 20",
            'street2': "Centro", 'zip': '01001-000', 'city': "São Paulo"})
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.book = cls.env['product.product'].create({
            'name': "Livro em Falta", 'type': 'consu', 'is_storable': True,
            'list_price': 50.0, 'barcode': '9786500000017',
            'invoice_policy': 'delivery',
            'seller_ids': [(0, 0, {'partner_id': cls.printer.id,
                                   'price': 12.0})]})
        cls.other = cls.env['product.product'].create({
            'name': "Livro sem Meta", 'type': 'consu', 'is_storable': True,
            'list_price': 40.0, 'invoice_policy': 'delivery'})
        cls.dropship = cls.env.ref('stock_dropshipping.route_drop_shipping')
        cls.freight_product = cls.env['product.product'].create({
            'name': "Frete Meta", 'type': 'service'})
        cls.carrier = cls.env['delivery.carrier'].create({
            'name': "Meta Brasil (frete)", 'delivery_type': 'metabrasil',
            'product_id': cls.freight_product.id})

    QUOTE = {'shippingCarrier': [
        {'name': "Jadlog", 'cnpj': '11222333000144', 'code': 7,
         'shippingServices': [{'code': 71, 'price': '23.50', 'days': '5'},
                              {'code': 72, 'price': '41.00', 'days': '2'}]},
    ], 'totalWeight': 1.2, 'totalVolumes': 1}

    def setUp(self):
        super().setUp()
        # Meta Brasil's freight quote is the one call that leaves the house:
        # answer it here, the ORM stays real.
        self.quote_answer = (200, self.QUOTE)
        self.patch(type(self.env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: self.quote_answer)

    @staticmethod
    def _goods(order):
        return order.order_line.filtered(lambda l: not l.is_delivery)

    def _stock(self, product, qty):
        self.env['stock.quant']._update_available_quantity(
            product, self.warehouse.lot_stock_id, qty)

    def _sale(self, lines):
        so = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'client_order_ref': 'PO-LIVRARIA-77',
            'order_line': [(0, 0, {'product_id': p.id, 'product_uom_qty': q,
                                   'price_unit': price})
                           for p, q, price in lines],
        })
        so.action_confirm()
        return so

    def _ship_available(self, so, backorder=True):
        """What the depot does today: validate what is on the shelf. Odoo
        asks about the rest; with a backorder, the rest waits there."""
        picking = so.picking_ids
        picking.action_assign()
        picking.move_ids.picked = True
        picking.with_context(cancel_backorder=not backorder)._action_done()
        return picking, so.picking_ids - picking

    def _refuse(self, picking, **qty_by_product):
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': picking.id})
        wizard._load_lines()
        for line in wizard.line_ids:
            if line.product_id.name in qty_by_product:
                line.qty_refuse = qty_by_product[line.product_id.name]
        wizard.action_confirm()
        return self.env['sale.order'].search(
            [('shortage_picking_id', '=', picking.id)])

    def _scenario(self):
        """10 sold, 6 on the shelf: 6 ship, the backorder keeps 4."""
        self._stock(self.book, 6)
        so = self._sale([(self.book, 10, 47.5)])
        shipped, backorder = self._ship_available(so)
        return so, shipped, backorder

    # -- the happy path --------------------------------------------------
    def test_dropship_the_backorder(self):
        so, shipped, backorder = self._scenario()
        self.assertEqual(backorder.move_ids.product_uom_qty, 4)
        self.assertTrue(backorder.can_refuse_shortage)
        shortage = self._refuse(backorder)

        self.assertEqual(backorder.state, 'cancel')
        self.assertEqual(shipped.state, 'done')
        self.assertEqual(shipped.move_ids.quantity, 6)
        if 'delivery_cancel_alert_ids' in so._fields:
            # dropship is a cancellation with an owner: no silent-cancel alarm
            self.assertFalse(so.delivery_cancel_alert_ids)

        line = so.order_line
        self.assertEqual(line.product_uom_qty, 6)
        self.assertEqual(line.qty_delivered, 6)
        self.assertEqual(line.shortage_qty_refused, 4)
        self.assertEqual(line.price_unit, 47.5)  # shrinking does not reprice

        self.assertEqual(len(shortage), 1)
        self.assertEqual(shortage.state, 'draft')
        self.assertEqual(shortage.shortage_origin_id, so)
        self.assertEqual(shortage.shortage_picking_id, backorder)
        self.assertEqual(shortage.partner_shipping_id, so.partner_shipping_id)
        self.assertEqual(shortage.client_order_ref, 'PO-LIVRARIA-77')
        child = self._goods(shortage)
        self.assertEqual(child.product_uom_qty, 4)
        self.assertEqual(child.price_unit, 47.5)  # the sale's price, not the list's
        self.assertIn(self.dropship, child.route_ids)
        self.assertEqual(child.shortage_origin_line_id, line)

        self.assertTrue(so.shortage_pending)
        self.assertEqual(so.shortage_child_count, 1)
        self.assertIn(shortage.name, line.shortage_summary)
        self.assertEqual(backorder.shortage_sale_count, 1)
        self.assertFalse(shortage.activity_ids)  # the banner is enough

    def test_original_order_does_not_reorder(self):
        """Running the stock rules again must not bring the refused books
        back to the depot."""
        so, _shipped, backorder = self._scenario()
        self._refuse(backorder)
        so.order_line._action_launch_stock_rule()
        self.assertFalse(so.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')))

    def test_backorder_keeps_only_whats_missing(self):
        self._stock(self.book, 2)
        self._stock(self.other, 3)
        so = self._sale([(self.book, 5, 50.0), (self.other, 3, 40.0)])
        _shipped, backorder = self._ship_available(so)
        self.assertEqual(backorder.move_ids.product_id, self.book)
        shortage = self._refuse(backorder)
        self.assertEqual(self._goods(shortage).product_uom_qty, 3)
        self.assertEqual(backorder.state, 'cancel')

    def test_partial_refusal_keeps_the_rest_waiting(self):
        so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder, **{"Livro em Falta": 1})
        self.assertEqual(backorder.move_ids.product_uom_qty, 3)
        self.assertNotIn(backorder.state, ('done', 'cancel'))
        self.assertEqual(so.order_line.product_uom_qty, 9)
        self.assertEqual(self._goods(shortage).product_uom_qty, 1)

    # -- where nothing happens -------------------------------------------
    def test_not_a_backorder_no_button(self):
        """Before the depot validates, the delivery is Odoo's business."""
        self._stock(self.book, 6)
        so = self._sale([(self.book, 10, 47.5)])
        picking = so.picking_ids
        picking.action_assign()
        self.assertFalse(picking.can_refuse_shortage)
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': picking.id})
        wizard._load_lines()
        self.assertTrue(wizard.block_reason)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(picking.move_ids.product_uom_qty, 10)

    def test_no_backorder_nothing_happens(self):
        self._stock(self.book, 6)
        so = self._sale([(self.book, 10, 47.5)])
        _shipped, backorder = self._ship_available(so, backorder=False)
        self.assertFalse(backorder)
        self.assertFalse(self.env['sale.order'].search(
            [('shortage_origin_id', '=', so.id)]))

    def test_title_without_meta_stays_on_backorder(self):
        self._stock(self.other, 1)
        so = self._sale([(self.other, 3, 40.0)])
        _shipped, backorder = self._ship_available(so)
        # the button is on every backorder; the wizard says why not
        self.assertTrue(backorder.can_refuse_shortage)
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': backorder.id})
        wizard._load_lines()
        self.assertTrue(wizard.line_ids.ineligible_reason)
        self.assertEqual(wizard.line_ids.qty_refuse, 0)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_every_backorder_shows_the_escape_route(self):
        """Owner's call: the button is on every open backorder, and the
        wizard explains -- here, nothing is missing any more."""
        so, _shipped, backorder = self._scenario()
        self._stock(self.book, 4)
        backorder.action_assign()
        self.assertEqual(backorder.state, 'assigned')
        self.assertTrue(backorder.can_refuse_shortage)
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': backorder.id})
        wizard._load_lines()
        self.assertIn("Nothing is missing", wizard.block_reason)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_cannot_refuse_more_than_missing(self):
        _so, _shipped, backorder = self._scenario()
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': backorder.id})
        wizard._load_lines()
        wizard.line_ids.qty_refuse = 5
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_invoiced_line_is_refused(self):
        self.book.invoice_policy = 'order'
        self._stock(self.book, 6)
        so = self._sale([(self.book, 10, 47.5)])
        so._create_invoices().action_post()
        _shipped, backorder = self._ship_available(so)
        with self.assertRaises(UserError):
            self._refuse(backorder)
        self.assertEqual(backorder.move_ids.product_uom_qty, 4)

    def _deliver_dropship(self, shortage):
        shortage.action_confirm()
        po = shortage.metabrasil_purchase_order_ids
        po.button_confirm()
        dropship = po.picking_ids
        dropship.move_ids.quantity = dropship.move_ids.product_uom_qty
        dropship.move_ids.picked = True
        dropship._action_done()
        return dropship

    def test_invoice_kept_by_origin(self):
        """A channel whose orders arrive invoiced (Olist): the original
        stays whole, the attached order only delivers, and Meta's delivery
        closes the original."""
        self.patch(type(self.env['sale.order']),
                   '_shortage_origin_keeps_invoice', lambda so: True)
        self.book.invoice_policy = 'order'
        self._stock(self.book, 6)
        so = self._sale([(self.book, 10, 47.5)])
        so._create_invoices().action_post()
        shipped, backorder = self._ship_available(so)
        shortage = self._refuse(backorder)

        line = so.order_line
        self.assertEqual(backorder.state, 'cancel')
        self.assertEqual(line.product_uom_qty, 10)  # the fiscal document
        self.assertEqual(line.qty_invoiced, 10)
        self.assertEqual(line.shortage_qty_kept, 4)
        self.assertEqual(line.qty_delivered, 6)
        child = self._goods(shortage)
        self.assertTrue(child.shortage_billed_by_origin)

        # the depot is not asked for the 4 again
        so.order_line._action_launch_stock_rule()
        self.assertFalse(so.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')))

        self._deliver_dropship(shortage)
        self.assertEqual(child.qty_delivered, 4)
        self.assertEqual(child.qty_to_invoice, 0)
        self.assertEqual(shortage.invoice_status, 'no')
        line.invalidate_recordset(['qty_delivered'])
        self.assertEqual(line.qty_delivered, 10)
        self.assertEqual(shipped.move_ids.quantity, 6)

    def test_independent_invoices_on_an_ordinary_sale(self):
        so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        self.assertFalse(self._goods(shortage).shortage_billed_by_origin)
        self._deliver_dropship(shortage)
        self.assertEqual(self._goods(shortage).qty_to_invoice, 4)
        self.assertEqual(so.order_line.qty_delivered, 6)

    def test_amazon_is_blocked(self):
        if 'liber.amazon.unit' not in self.env:
            raise SkipTest("liber_amazon_vendor not installed")
        _so, _shipped, backorder = self._scenario()
        account = self.env['liber.amazon.account'].create({
            'name': "Amazon (teste)", 'company_id': self.company.id})
        self.env['liber.amazon.unit'].create({
            'account_id': account.id, 'code': 'GRU8',
            'partner_id': self.customer.id})
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': backorder.id})
        wizard._load_lines()
        self.assertTrue(wizard.block_reason)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    # -- the attached order -------------------------------------------------
    def test_attached_order_is_not_a_duplicate(self):
        so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        self.assertFalse(shortage.duplicated_order_ids)
        # a real copy of the original still warns
        copy = so.copy({'client_order_ref': so.client_order_ref})
        self.assertIn(so, copy.duplicated_order_ids)

    def test_lock(self):
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        line = self._goods(shortage)
        with self.assertRaises(ValidationError):
            line.route_ids = [(5, 0, 0)]
        with self.assertRaises(ValidationError):
            line.product_uom_qty = 5
        with self.assertRaises(ValidationError):
            shortage.order_line = [(0, 0, {'product_id': self.other.id,
                                           'product_uom_qty': 1})]
        other_customer = self.env['res.partner'].create({'name': "Outro"})
        with self.assertRaises(UserError):
            shortage.partner_id = other_customer
        line.product_uom_qty = 3  # the customer accepts less: allowed
        self.assertEqual(line.product_uom_qty, 3)

    def test_born_with_meta_freight(self):
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        self.assertEqual(shortage.carrier_id.delivery_type, 'metabrasil')
        self.assertEqual(shortage.metabrasil_carrier_code, 7)
        self.assertEqual(shortage.metabrasil_service_code, 71)  # the cheapest
        freight = shortage.order_line.filtered('is_delivery')
        self.assertEqual(len(freight), 1)
        # the shortage is ours: the customer pays no freight, we absorb it
        self.assertEqual(freight.price_unit, 0.0)
        self.assertEqual(shortage.shortage_freight_absorbed, 23.5)
        shortage._action_cancel()
        self.assertEqual(shortage.shortage_freight_absorbed, 0.0)

    def test_quote_down_keeps_method_and_blocks_confirm(self):
        self.quote_answer = (None, {'error': 'Meta Brasil offline'})
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        self.assertEqual(shortage.carrier_id.delivery_type, 'metabrasil')
        self.assertFalse(shortage.order_line.filtered('is_delivery'))
        with self.assertRaises(UserError):
            shortage.action_confirm()
        self.assertEqual(shortage.state, 'draft')

    def test_add_shipping_offers_only_meta(self):
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        motoboy = self.env['delivery.carrier'].create({
            'name': "Motoboy", 'delivery_type': 'fixed',
            'product_id': self.freight_product.id})
        wizard = self.env['choose.delivery.carrier'].create({
            'order_id': shortage.id, 'carrier_id': shortage.carrier_id.id})
        self.assertTrue(wizard.available_carrier_ids)
        self.assertNotIn(motoboy, wizard.available_carrier_ids)
        self.assertEqual(
            set(wizard.available_carrier_ids.mapped('delivery_type')),
            {'metabrasil'})

    def test_freight_method_is_locked(self):
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        other = self.env['delivery.carrier'].create({
            'name': "Motoboy", 'delivery_type': 'fixed',
            'product_id': self.freight_product.id})
        with self.assertRaises(UserError):
            shortage.carrier_id = other

    def test_confirm_ends_in_a_dropship_print_order(self):
        so, shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        shortage.action_confirm()  # nothing left to choose: it is dropship
        self.assertEqual(shortage.state, 'sale')
        self.assertFalse(so.shortage_pending)

        po = shortage.metabrasil_purchase_order_ids
        self.assertEqual(len(po), 1)
        self.assertEqual(po.dest_address_id, shortage.partner_shipping_id)
        self.assertEqual(po.order_line.product_qty, 4)
        # confirming the attached order already sent the print order
        self.assertEqual(po.state, 'purchase')
        self.assertEqual(po.metabrasil_status, 'included')
        self.assertTrue(po.metabrasil_simulated)
        self.assertEqual(
            po._metabrasil_prepare_payload()['pedidoType'], 'DROP_SHIP')
        # what the depot shipped is untouched
        self.assertEqual(shipped.move_ids.quantity, 6)
        self.assertEqual(shipped.state, 'done')

    def test_meta_api_contact_as_in_prod(self):
        """Prod: the company points at Meta's "API" contact, the book's
        vendor line at the company card. The button still shows, and the
        print order lands on the API contact, the one the integration sends."""
        api = self.env['res.partner'].create({
            'name': "API", 'parent_id': self.printer.id, 'type': 'contact'})
        self.company.metabrasil_partner_id = api
        so, _shipped, backorder = self._scenario()
        self.assertTrue(backorder.can_refuse_shortage)
        shortage = self._refuse(backorder)
        shortage.action_confirm()
        po = shortage.metabrasil_purchase_order_ids
        self.assertEqual(len(po), 1)
        self.assertEqual(po.partner_id, api)
        self.assertTrue(po.is_metabrasil)
        self.assertEqual(po.state, 'purchase')
        self.assertTrue(po.metabrasil_simulated)

    def test_meta_refusal_keeps_the_attached_order_a_quotation(self):
        """Meta refuses the print order: the attached order is not
        confirmed, and sales gets Meta's reason."""
        self.company.metabrasil_simulate_orders = False
        self.patch(type(self.env['metabrasil.api']), 'post_order',
                   lambda api, company, payload: (
                       400, {'mensagem': "ISBN não cadastrado no POD"}))
        _so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            shortage.action_confirm()
        self.assertIn("ISBN não cadastrado", str(caught.exception))
        shortage.invalidate_recordset()
        self.assertIn(shortage.state, ('draft', 'sent'))

    def test_cancel_counts_as_not_served(self):
        so, _shipped, backorder = self._scenario()
        shortage = self._refuse(backorder)
        self._goods(shortage).product_uom_qty = 3
        so.order_line.invalidate_recordset()
        self.assertEqual(so.order_line.shortage_qty_unserved, 1)
        shortage._action_cancel()
        so.order_line.invalidate_recordset()
        self.assertEqual(so.order_line.shortage_qty_unserved, 4)
        self.assertFalse(so.shortage_pending)
