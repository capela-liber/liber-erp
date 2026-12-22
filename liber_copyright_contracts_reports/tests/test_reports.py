# -*- coding: utf-8 -*-
"""Tests for the royalty statement: its total must equal the open balance
(the invariant the whole statement is built on), and the advance can reduce
what is payable but never below zero."""
from datetime import date, timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_reports")
class TestRoyaltyStatement(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The assertions read English messages: do not inherit the language
        # of whoever runs the suite.
        cls.env = cls.env(context=dict(cls.env.context, lang="en_US"))
        today = fields.Date.today()
        cls.author = cls.env["res.partner"].create({"name": "Lima Barreto"})
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Cliente"})
        cls.book = cls.env["product.template"].create({
            "name": "Policarpo Quaresma", "type": "consu", "list_price": 10.0})
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=30),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id,
                "product_id": cls.book.id,
                "tier_ids": [(0, 0, {"qty_from": 0, "qty_to": 0,
                                     "percentage": 10.0})],
            })],
        })
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()

    def _sell_and_book(self, qty, price=10.0, invoice_date=None):
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": invoice_date or fields.Date.today(),
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty,
                "price_unit": price,
            })],
        })
        move.action_post()
        self.royalty._book_royalties_from_invoices(move)

    def test_statement_total_equals_open_balance(self):
        """The docstring's promise: statement total == _edlab_open_balance."""
        self._sell_and_book(10)     # 100,00 @ 10% -> 10,00 owed
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(statement["accrued"], 10.0, places=2)
        self.assertAlmostEqual(
            statement["total"], self.royalty._edlab_open_balance(), places=2)
        self.assertEqual(len(statement["rows"]), 1)

    def test_advance_reduces_total_but_never_below_zero(self):
        """Advance bigger than the accruals: recoup caps at the accrued."""
        self.royalty.recoupable_advance = 1000.0
        self._sell_and_book(10)     # accrues 10,00; advance dwarfs it
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(
            statement["advance_recouped"], statement["accrued"], places=2)
        self.assertAlmostEqual(statement["total"], 0.0, places=2,
                               msg="an author never owes US on a statement")

    def _old_contract_paid_until_2014(self):
        """A migrated contract: signed in 2010, last payment 31/12/2014."""
        self.contract.signature_date = date(2010, 10, 22)
        self.royalty.sudo().last_payment_date = date(2014, 12, 31)

    def test_advance_before_last_payment_still_recouped(self):
        """The advance is booked at the signature (2010), BEFORE
        the last payment (2014), and nothing sold up to then covered it. It
        is still owed back, and the statement must deduct it exactly as the
        bill does -- it was dropping it for being dated before the cutoff."""
        self._old_contract_paid_until_2014()
        self.royalty.recoupable_advance = 4.0
        self._sell_and_book(10)     # 100,00 @ 10% -> 10,00 accrued today
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(statement["accrued"], 10.0, places=2)
        self.assertAlmostEqual(statement["advance_recouped"], 4.0, places=2)
        self.assertAlmostEqual(statement["total"], 6.0, places=2)
        self.assertAlmostEqual(
            statement["total"], self.royalty._edlab_open_balance(), places=2,
            msg="statement and bill must be the same number")

    def test_advance_before_last_payment_larger_than_sales(self):
        """Same case with an advance the sales do not cover yet: everything
        earned goes to recoup it and nothing is payable."""
        self._old_contract_paid_until_2014()
        self.royalty.recoupable_advance = 1000.0
        self._sell_and_book(10)
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(statement["advance_recouped"], 10.0, places=2)
        self.assertAlmostEqual(statement["total"], 0.0, places=2)
        self.assertAlmostEqual(
            self.royalty._edlab_advance_left_to_recoup(fields.Date.today()),
            1000.0, places=2)

    def test_advance_settled_by_past_payment_not_recouped_twice(self):
        """Counter-proof: when sales before the last payment covered the
        advance, the cutoff settled it, and it is NOT deducted again."""
        self._old_contract_paid_until_2014()
        self.royalty.recoupable_advance = 5.0
        self._sell_and_book(10, invoice_date=date(2014, 6, 2))  # 10,00 > 5,00
        self._sell_and_book(10)                                   # 10,00 open
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(statement["accrued"], 10.0, places=2)
        self.assertAlmostEqual(statement["advance_recouped"], 0.0, places=2)
        self.assertAlmostEqual(statement["total"], 10.0, places=2)
        self.assertAlmostEqual(
            statement["total"], self.royalty._edlab_open_balance(), places=2)

    def test_advance_left_without_analytic_account_is_zero(self):
        """Edge: a line without analytic account has nothing booked."""
        self.royalty.analytic_account_id = False
        self.assertEqual(
            self.royalty._edlab_advance_left_to_recoup(fields.Date.today()),
            0.0)

    def test_manual_irrf_percentage(self):
        if "edlab_irrf_mode" in self.author._fields:
            self.author.edlab_irrf_mode = "manual"
        self.author.edlab_irrf_percentage = 15.0
        self._sell_and_book(100)    # 1.000,00 @ 10% -> 100,00 owed
        statement = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(statement["irrf"], 15.0, places=2)
        self.assertAlmostEqual(
            statement["net"], statement["total"] - statement["irrf"], places=2)
