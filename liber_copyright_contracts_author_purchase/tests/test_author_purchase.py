# -*- coding: utf-8 -*-
"""Author purchases: the price rule that knows the buyer, the journal only
authors in force may use, and the offset on the author bill after the IRRF."""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from .common import AuthorPurchaseCommon
from odoo.addons.liber_copyright_contracts_reports.tests.test_statement_layout import styled_tables


@tagged("post_install", "-at_install", "copyright_author_purchase")
class TestAuthorPurchase(AuthorPurchaseCommon, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_author()

    # ------------------------------------------------------------------
    # The price list
    # ------------------------------------------------------------------
    def test_own_works_at_50_and_catalogue_at_30(self):
        order = self._order(self.author, [(self.own_book, 2), (self.other_book, 2)])
        own, other = order.order_line
        self.assertAlmostEqual(own.price_subtotal, 100.0, places=2)    # 2 x 100 x 50%
        self.assertAlmostEqual(other.price_subtotal, 140.0, places=2)  # 2 x 100 x 70%

    def test_someone_without_a_contract_gets_only_the_catalogue_rule(self):
        order = self._order(self.stranger, [(self.own_book, 1)])
        self.assertAlmostEqual(order.order_line.price_subtotal, 70.0, places=2)

    def test_expired_contract_loses_the_own_works_price(self):
        self.contract.sudo().write({
            "expiration_date": fields.Date.today() - timedelta(days=1)})
        order = self._order(self.author, [(self.own_book, 1)])
        self.assertAlmostEqual(order.order_line.price_subtotal, 70.0, places=2)

    def test_heir_who_took_over_the_line_buys_as_the_author(self):
        heir = self.env["res.partner"].create({"name": "Filho do autor"})
        self.royalty.partner_id = heir
        heir_order = self._order(heir, [(self.own_book, 1)])
        self.assertAlmostEqual(heir_order.order_line.price_subtotal, 50.0, places=2)
        author_order = self._order(self.author, [(self.own_book, 1)])
        self.assertAlmostEqual(author_order.order_line.price_subtotal, 70.0, places=2)

    def test_own_works_rule_wins_whatever_the_creation_order(self):
        """Core sorts rules by id desc: a catalogue rule created AFTER the
        own-works rule must not shadow it."""
        self.env["product.pricelist.item"].create({
            "pricelist_id": self.pricelist.id, "applied_on": "3_global",
            "compute_price": "percentage", "percent_price": 30})
        order = self._order(self.author, [(self.own_book, 1)])
        self.assertAlmostEqual(order.order_line.price_subtotal, 50.0, places=2)

    def test_authors_list_is_global(self):
        """Uma lista só para todas as empresas da casa: sem empresa."""
        self.assertFalse(self.pricelist.company_id)
        self.assertFalse(self.pricelist.item_ids.company_id,
                         "as regras herdam a empresa: presas, somem para as outras empresas")

    def test_settings_come_filled(self):
        self.assertEqual(self.company.contract_author_pricelist_id, self.pricelist)
        self.assertTrue(self.journal)
        self.assertEqual(self.journal.default_account_id, self.offset_account)
        self.assertTrue(self.offset_account.reconcile)
        # Idempotent: a second call creates nothing new.
        self.assertEqual(self.company._edlab_ensure_purchase_journal(), self.journal)

    # ------------------------------------------------------------------
    # The journal
    # ------------------------------------------------------------------
    def test_author_pays_with_royalties(self):
        invoice = self._buy_with_royalties(self.author, [(self.own_book, 2)])
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertAlmostEqual(
            self.author._edlab_purchase_pending(self.company), 100.0, places=2)

    def test_stranger_cannot_pay_with_royalties(self):
        order = self._order(self.stranger, [(self.other_book, 1)])
        order.action_confirm()
        invoice = order._create_invoices()
        invoice.action_post()
        with self.assertRaises(UserError):
            self._pay(invoice, journal=self.journal)
        # ...but pays like anyone else with the bank.
        bank = self.env["account.journal"].search([
            ("type", "=", "bank"), ("company_id", "=", self.company.id),
            ("id", "!=", self.journal.id)], limit=1)
        self._pay(invoice, journal=bank)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))

    def test_expired_contract_cannot_pay_with_royalties(self):
        order = self._order(self.author, [(self.own_book, 1)])
        order.action_confirm()
        invoice = order._create_invoices()
        invoice.action_post()
        self.contract.sudo().state = "expired"
        with self.assertRaises(UserError):
            self._pay(invoice, journal=self.journal)

    # ------------------------------------------------------------------
    # The offset on the author's bill
    # ------------------------------------------------------------------
    def _line(self, bill, pred):
        return bill.invoice_line_ids.filtered(pred)

    def test_bill_withholds_irrf_on_gross_then_offsets(self):
        self._accrue_royalties(100)                                   # 1.000,00
        self._buy_with_royalties(self.author, [(self.own_book, 6)])   # 300,00
        bill = self._bill()
        irrf = self._line(bill, lambda l: l.edlab_irrf_withholding)
        offset = self._line(bill, lambda l: l.edlab_purchase_offset)
        self.assertAlmostEqual(irrf.price_subtotal, -100.0, places=2,
                               msg="IRRF on the GROSS 1.000, not on 700")
        self.assertAlmostEqual(offset.price_subtotal, -300.0, places=2)
        self.assertAlmostEqual(bill.amount_total, 600.0, places=2)
        self.assertEqual(offset.account_id, self.offset_account)

    def test_purchase_bigger_than_the_net_waits_for_the_next_bill(self):
        self._accrue_royalties(100)                                   # 1.000 -> net 900
        self._buy_with_royalties(self.author, [(self.own_book, 30)])  # 1.500,00
        bill = self._bill()
        offset = self._line(bill, lambda l: l.edlab_purchase_offset)
        self.assertAlmostEqual(offset.price_subtotal, -900.0, places=2)
        self.assertAlmostEqual(bill.amount_total, 0.0, places=2, msg="never negative")
        bill.action_post()
        self.assertAlmostEqual(
            self.author._edlab_purchase_pending(self.company), 600.0, places=2)

    def test_posting_the_bill_reconciles_the_offset_account(self):
        self._accrue_royalties(100)
        self._buy_with_royalties(self.author, [(self.own_book, 6)])
        bill = self._bill()
        bill.action_post()
        self.assertAlmostEqual(
            self.author._edlab_purchase_pending(self.company), 0.0, places=2)
        open_lines = self.author._edlab_purchase_offset_lines(self.company)
        self.assertFalse(open_lines, "the offset account is clean for the author")

    def test_two_contracts_never_deduct_the_same_purchase_twice(self):
        work2 = self._book("Segundo livro do autor", 100.0)
        contract2 = self.env["edlab.contract"].create({
            "signature_date": fields.Date.today() - timedelta(days=10),
            "royalty_line_ids": [Command.create({
                "partner_id": self.author.id, "product_id": work2.id,
                "tier_ids": [Command.create({"percentage": 10.0})]})],
        })
        contract2.action_validate()
        contract2.royalty_line_ids.action_create_analytic_account()
        self._accrue_royalties(100)                                   # contract 1: 1.000
        sale = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": work2.product_variant_id.id, "quantity": 100,
                "price_unit": 100.0, "tax_ids": [Command.clear()]})],
        })
        sale.action_post()
        self._pay(sale)
        contract2.action_fill_royalty_lines()                         # contract 2: 1.000
        self._buy_with_royalties(self.author, [(self.own_book, 24)])  # 1.200
        (self.contract | contract2).action_generate_royalty_bills()
        offsets = (self.contract.edlab_bill_ids | contract2.edlab_bill_ids
                   ).invoice_line_ids.filtered("edlab_purchase_offset")
        self.assertAlmostEqual(-sum(offsets.mapped("price_subtotal")), 1200.0, places=2)

    def test_no_purchase_no_offset_line(self):
        self._accrue_royalties(100)
        bill = self._bill()
        self.assertFalse(self._line(bill, lambda l: l.edlab_purchase_offset))
        self.assertAlmostEqual(bill.amount_total, 900.0, places=2)

    # ------------------------------------------------------------------
    # Statement and smart button
    # ------------------------------------------------------------------
    def test_statement_declares_the_purchases(self):
        self._accrue_royalties(100)
        invoice = self._buy_with_royalties(self.author, [(self.own_book, 6)])
        st = self.author._edlab_royalty_statement()
        self.assertEqual(len(st["book_purchases"]), 1)
        self.assertEqual(st["book_purchases"][0]["invoice"], invoice.name)
        self.assertAlmostEqual(st["book_purchases_pending"], 300.0, places=2)
        self.assertAlmostEqual(st["book_purchases_offset"], 300.0, places=2)
        self.assertAlmostEqual(st["net_after_purchases"], st["net"] - 300.0, places=2)

    def test_statement_pdf_renders_the_section(self):
        self._accrue_royalties(100)
        invoice = self._buy_with_royalties(self.author, [(self.own_book, 6)])
        report = self.env.ref(
            "liber_copyright_contracts_reports.action_report_royalty_statement")
        html, _kind = self.env["ir.actions.report"]._render_qweb_html(
            report, self.author.ids)
        # The invoice number, not the heading: a Brazilian beneficiary reads
        # the statement in Portuguese whatever the user's language.
        self.assertIn(invoice.name, html.decode())
        # The section's table escapes the company layout's table style.
        self.assertEqual(styled_tables(html.decode()), [])

    def test_smart_button_lists_author_purchase_invoices_only(self):
        """Consulta: o botão do contrato lista as faturas de compra de autor
        dos favorecidos; não abre pedido nem cria nada."""
        invoice = self._buy_with_royalties(self.author, [(self.own_book, 1)])
        plain = self._invoice(self.author, [(self.own_book, 1)])
        self._pay(plain)  # paga em dinheiro: não é compra de autor
        action = self.contract.action_view_author_purchases()
        found = self.env["account.move"].search(action["domain"])
        self.assertIn(invoice, found)
        self.assertNotIn(plain, found)
        self.assertFalse(action["context"]["create"])
        self.assertEqual(self.contract.edlab_purchase_count, 1)
