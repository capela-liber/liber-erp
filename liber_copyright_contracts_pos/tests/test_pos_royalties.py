# -*- coding: utf-8 -*-
"""Counter sales (PoS, no invoice) accrue royalties like invoices do.

Asked on 17/11/2026: the PoS goes live at the fairs soon, and "venda é
venda" -- a copy sold at the counter owes its author the same as one sold
on an invoice. Money math is hand-computed in the asserts."""
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

from .common import PosRoyaltyMixin


@tagged("post_install", "-at_install", "copyright_pos")
class TestPosRoyalties(PosRoyaltyMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_pos_royalty()

    def _book(self, invoices=None):
        return self.royalty._book_royalties_from_invoices(
            invoices or self.env["account.move"])

    def _accruals(self):
        return self.env["account.analytic.line"].search(
            self.royalty._edlab_accrual_entry_domain(), order="date, id")

    def _invoice(self, qty, days_ago):
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today() - timedelta(days=days_ago),
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty, "price_unit": 10.0, "tax_ids": [(6, 0, [])]})],
        })
        move.action_post()
        return move

    def test_counter_sale_accrues(self):
        """Happy path: 3 copies x R$ 10 at 7% = R$ 2,10, ref = the ticket."""
        order = self._pos_sale(3)
        self._book()
        line = self._accruals()
        self.assertEqual(len(line), 1)
        self.assertAlmostEqual(line.amount, -2.10, places=2)
        self.assertEqual(line.ref, order.name)
        self.assertEqual(line.edlab_source_pos_line_id, order.lines)
        self.assertEqual(line.date, fields.Date.today())
        self.assertTrue(line.general_account_id,
                        "a PoS accrual books to the royalty expense account")

    def test_booking_is_idempotent(self):
        self._pos_sale(3)
        self._book()
        self._book()
        self.assertEqual(len(self._accruals()), 1)

    def test_invoice_and_counter_share_the_cumulative(self):
        """8 copies invoiced, then 5 at the counter: the counter sale is the
        11th-13th copy, so it pays the 8% tier."""
        invoice = self._invoice(8, days_ago=2)
        self._pos_sale(5, days_ago=1)
        self._book(invoice)
        lines = self._accruals()
        self.assertEqual(len(lines), 2)
        self.assertAlmostEqual(lines[0].amount, -5.60, places=2)  # 80 @ 7%
        self.assertAlmostEqual(lines[1].amount, -4.00, places=2)  # 50 @ 8%
        self.assertEqual(lines[1].edlab_royalty_percentage, 8.0)

    def test_invoiced_order_accrues_through_its_invoice_only(self):
        """An invoiced ticket must not pay twice."""
        order = self._pos_sale(3)
        order.account_move = self._invoice(3, days_ago=0)
        self._book()
        self.assertFalse(self._accruals())

    def test_unpaid_and_cancelled_orders_accrue_nothing(self):
        self._pos_sale(3, state="draft")
        self._pos_sale(4, state="cancel")
        self._book()
        self.assertFalse(self._accruals())

    def test_return_does_not_deduct(self):
        """Edge: a counter return (negative qty) is not booked, mirroring
        credit notes on the invoice side."""
        self._pos_sale(3)
        self._pos_sale(-1)
        self._book()
        self.assertEqual(len(self._accruals()), 1)

    def test_sale_outside_the_term_accrues_nothing(self):
        self._pos_sale(3, days_ago=60)  # signed 30 days ago
        self._book()
        self.assertFalse(self._accruals())

    def test_cutoff_and_statement_see_counter_sales(self):
        """The payment cutoff settles counter accruals like invoice ones."""
        self._pos_sale(3, days_ago=1)
        self.royalty.last_payment_date = fields.Date.today()
        self._book()
        settle = self.env["account.analytic.line"].search(
            [("edlab_payment_cutoff_line_id", "=", self.royalty.id)])
        self.assertAlmostEqual(settle.amount, 2.10, places=2)

    def test_debts_report_lists_counter_sales(self):
        self._pos_sale(3)
        self._book()
        action = self.env.ref(
            "liber_copyright_contracts_analytics.action_edlab_royalty_debts")
        from odoo.tools.safe_eval import safe_eval
        found = self.env["account.analytic.line"].search(
            safe_eval(action.domain) + [("account_id", "=", self.account.id)])
        self.assertEqual(len(found), 1)
