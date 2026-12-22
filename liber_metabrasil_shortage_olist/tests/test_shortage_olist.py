# -*- coding: utf-8 -*-
"""Dropship on an Olist order: the invoice stays whole, the SAC sees it."""
from odoo.tests.common import TransactionCase, tagged

from .common import QUOTE, olist_world, refuse


@tagged('post_install', '-at_install')
class TestShortageOlist(TransactionCase):

    def setUp(self):
        super().setUp()
        # Meta Brasil's freight quote is the one call that leaves the house.
        self.patch(type(self.env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: (200, QUOTE))
        (self.so, self.olist, self.book,
         self.shipped, self.backorder) = olist_world(self.env)

    def test_olist_order_keeps_its_invoice(self):
        self.assertTrue(self.so._shortage_origin_keeps_invoice())
        shortage = refuse(self.env, self.backorder)
        line = self.so.order_line
        self.assertEqual(line.product_uom_qty, 10)
        self.assertEqual(line.qty_invoiced, 10)
        self.assertEqual(line.shortage_qty_kept, 4)
        self.assertTrue(shortage.order_line.filtered(
            lambda l: not l.is_delivery).shortage_billed_by_origin)
        self.assertEqual(shortage.shortage_olist_order_id, self.olist)
        # Olist value and the sale still match: no false divergence
        self.olist.invalidate_recordset()
        self.assertEqual(self.olist.divergencia_valor, 0.0)

    def test_sac_sees_the_second_package(self):
        self.assertFalse(self.olist.tem_dropship)
        shortage = refuse(self.env, self.backorder)
        self.olist.invalidate_recordset()
        self.assertTrue(self.olist.tem_dropship)
        self.assertIn(shortage.name, self.olist.dropship_resumo)
        self.assertIn("aguarda o comercial", self.olist.dropship_resumo)
        self.assertIn("4 × Livro do Olist (direto da gráfica)",
                      self.olist.sac_itens_pendentes)
        self.assertEqual(self.olist.dropship_frete_absorvido, 23.5)
        self.assertEqual(self.olist.dropship_prazo_dias, 5)

        shortage.action_confirm()
        po = shortage.metabrasil_purchase_order_ids
        po.button_confirm()
        self.olist.invalidate_recordset()
        self.assertIn("na gráfica", self.olist.dropship_resumo)
        self.assertFalse(self.olist.dropship_rastreio_codigo)
        # Meta's status cron brings the tracking home on the dropship picking
        dropship = shortage.picking_ids.filtered(lambda p: p.state != 'cancel')
        self.assertTrue(dropship)
        self.assertEqual(dropship.purchase_id, po)
        dropship.write({'carrier_tracking_ref': 'AW123456789BR',
                        'metabrasil_tracking_url': 'https://rastreio.example/AW123456789BR'})
        self.olist.invalidate_recordset()
        self.assertEqual(self.olist.dropship_rastreio_codigo, 'AW123456789BR')
        self.assertEqual(self.olist.dropship_rastreio_url,
                         'https://rastreio.example/AW123456789BR')
        template = self.env.ref(
            'liber_metabrasil_shortage_olist.mail_template_sac_dropship')
        body = template._render_field('body_html', self.olist.ids)[self.olist.id]
        self.assertIn("AW123456789BR", body)
        self.assertIn(self.olist, self.env['olist.order'].search(
            [('tem_dropship', '=', True)]))

    def test_items_tab_shows_the_truck(self):
        line = self.olist.line_ids
        self.assertEqual(line.dropship_falta_enviar, 0)
        self.assertEqual(line.sac_falta_enviar, 4)      # backorder of 4
        shortage = refuse(self.env, self.backorder)
        line.invalidate_recordset()
        # the backorder went to dropship: the depot owes nothing more, the
        # printer owes the 4
        self.assertEqual(line.sac_falta_enviar, 0)
        self.assertEqual(line.dropship_falta_enviar, 4)
        action = line.action_dropship_resumo()
        self.assertIn(shortage.name, action['params']['message'])
        shortage._action_cancel()
        line.invalidate_recordset()
        self.assertEqual(line.dropship_falta_enviar, 0)

    def test_dropship_reply_template(self):
        refuse(self.env, self.backorder)
        template = self.env.ref(
            'liber_metabrasil_shortage_olist.mail_template_sac_dropship')
        body = template._render_field('body_html', self.olist.ids)[self.olist.id]
        self.assertIn("dois pacotes", body)
        self.assertIn("direto da gráfica", body)
        self.assertIn("Livro do Olist", body)

    def test_cancel_leaves_a_refund_for_finance(self):
        shortage = refuse(self.env, self.backorder)
        shortage._action_cancel()
        self.assertTrue(any(
            "refund" in (m.body or '') for m in self.so.message_ids),
            "the original says the refund is up to finance")
        self.olist.invalidate_recordset()
        self.assertIn("cancelada", self.olist.dropship_resumo)


@tagged('post_install', '-at_install')
class TestShortageOlistNoteNotLinked(TransactionCase):
    """The Olist note exists, but the sale lines in Odoo are not invoiced yet
    (the XML sync links it later): the original still stays whole."""

    def setUp(self):
        super().setUp()
        self.patch(type(self.env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: (200, QUOTE))
        (self.so, self.olist, _book, _shipped,
         self.backorder) = olist_world(self.env, invoiced=False)

    def test_original_stays_whole_and_attached_never_invoices(self):
        shortage = refuse(self.env, self.backorder)
        line = self.so.order_line
        self.assertEqual(line.product_uom_qty, 10)
        self.assertEqual(line.qty_invoiced, 0)
        self.assertEqual(line.shortage_qty_kept, 4)
        goods = shortage.order_line.filtered(lambda l: not l.is_delivery)
        self.assertTrue(goods.shortage_billed_by_origin)
        shortage.action_confirm()
        self.assertEqual(goods.qty_to_invoice, 0)
        self.assertEqual(shortage.invoice_status, 'no')


@tagged('post_install', '-at_install')
class TestShortageOlistAddress(TransactionCase):
    """As in prod: the Olist customer has no address in Odoo (Olist ships
    with its own label); the address is in the Olist order detail."""

    def setUp(self):
        super().setUp()
        self.patch(type(self.env['metabrasil.api']), 'freight_rates',
                   lambda api, company, cep, items: (200, QUOTE))
        (self.so, self.olist, _book, _shipped,
         self.backorder) = olist_world(self.env, address_in_odoo=False)

    def test_ships_to_the_olist_address(self):
        self.assertFalse(self.so.partner_shipping_id.zip)
        self.assertTrue(self.backorder.can_refuse_shortage)
        shortage = refuse(self.env, self.backorder)
        ship = shortage.partner_shipping_id
        self.assertEqual(ship.parent_id, self.so.partner_id)
        self.assertEqual(ship.type, 'delivery')
        self.assertEqual(ship.zip, '01226-010')
        self.assertEqual(ship.street2, "Santa Cecília")
        self.assertEqual(ship.state_id.code, 'SP')
        # the complement rides in the street line, the number stays apart
        PO = self.env['purchase.order']
        self.assertEqual(PO._metabrasil_split_street(ship.street),
                         ("Rua das Palmeiras (apto 12)", '45'))
        self.assertEqual(shortage.carrier_id.delivery_type, 'metabrasil')
        self.assertEqual(shortage.shortage_freight_absorbed, 23.5)
        shortage.action_confirm()
        po = shortage.metabrasil_purchase_order_ids
        self.assertEqual(po.dest_address_id, ship)

    def test_no_postcode_anywhere_blocks(self):
        self.olist.raw_json = '{"numero": "900"}'
        wizard = self.env['liber.shortage.refuse'].create(
            {'picking_id': self.backorder.id})
        wizard._load_lines()
        self.assertIn("postcode", wizard.block_reason)
        self.assertEqual(self.env['res.partner'].search_count(
            [('parent_id', '=', self.so.partner_id.id)]), 0)
