# -*- coding: utf-8 -*-
"""Remessa notes never accrue royalties.

Reported 17/11/2026 from the n-1 royalty statements: REM-C (consignment),
REM-B (bonus) and REM-F (fair shipment) notes are out_invoices that
`liber_nfe_remessa` auto-settles on posting, so they looked like paid sales
and accrued 10% each. A remessa moves stock; the sale is another document.
"""
from datetime import timedelta
from unittest import SkipTest

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_analytics")
class TestRemessaExclusion(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "is_remessa" not in cls.env["account.journal"]._fields:
            raise SkipTest("liber_nfe_remessa not installed: no remessa journal")
        today = fields.Date.today()
        cls.author = cls.env["res.partner"].create({"name": "Autora Remessa"})
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Consignada"})
        cls.book = cls.env["product.template"].create({
            "name": "Livro Consignado", "type": "consu", "list_price": 10.0})
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=30),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id,
                "product_id": cls.book.id,
                "tier_ids": [(0, 0, {"qty_from": 0, "qty_to": 0, "percentage": 10.0})],
            })],
        })
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()
        cls.account = cls.royalty.analytic_account_id
        # A sales journal of our own, flipped to remessa when a test needs
        # it: the engine judges by the journal only, so this avoids dragging
        # the whole auto-settle setup (fiscal position, mirror account) in.
        cls.rem_journal = cls.env["account.journal"].create({
            "name": "Remessas (teste DA)", "code": "TRDA", "type": "sale",
            "company_id": cls.env.company.id,
        })

    def _invoice(self, qty, journal=None):
        vals = {
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty, "price_unit": 10.0,
            })],
        }
        if journal:
            vals["journal_id"] = journal.id
        move = self.env["account.move"].create(vals)
        move.action_post()
        return move

    def _accruals(self):
        return self.env["account.analytic.line"].search([
            ("account_id", "=", self.account.id),
            ("edlab_source_move_line_id", "!=", False),
        ])

    def test_sale_still_accrues(self):
        """Happy path: a sale in a sales journal books its 10%."""
        sale = self._invoice(5)
        self.royalty._book_royalties_from_invoices(sale)
        self.assertAlmostEqual(self._accruals().amount, -5.0, places=2)

    def test_remessa_note_accrues_nothing(self):
        """The bug: a remessa note handed to the engine books nothing, and
        does not count toward the cumulative quantity of the next sale."""
        remessa = self._invoice(7, journal=self.rem_journal)
        self.rem_journal.is_remessa = True
        self.assertTrue(remessa._edlab_is_remessa_note())
        sale = self._invoice(3)
        self.royalty._book_royalties_from_invoices(remessa + sale)
        accruals = self._accruals()
        self.assertEqual(len(accruals), 1)
        self.assertEqual(accruals.edlab_source_move_line_id.move_id, sale)
        self.assertEqual(accruals.unit_amount, 3.0)

    def test_invoice_domain_skips_remessa_journals(self):
        domain = self.contract._edlab_royalty_invoice_domain()
        self.assertIn(("journal_id.is_remessa", "!=", True), domain)

    def test_purge_removes_remessa_accruals(self):
        """Migration: what a remessa already booked is deleted; sales stay."""
        remessa = self._invoice(7, journal=self.rem_journal)
        sale = self._invoice(3)
        # Booked while the journal was still a plain sales journal -- the
        # state prod was in before the fix.
        self.royalty._book_royalties_from_invoices(remessa + sale)
        self.assertEqual(len(self._accruals()), 2)
        self.rem_journal.is_remessa = True

        removed, kept = self.env["account.analytic.line"]._edlab_purge_remessa_accruals()
        self.assertEqual(removed, 1)
        self.assertFalse(kept)
        self.assertEqual(self._accruals().edlab_source_move_line_id.move_id, sale)

    def test_purge_keeps_what_a_payment_already_settled(self):
        """Edge: an accrual under the payment cutoff was already paid out;
        deleting it would leave the account owing the author money back."""
        remessa = self._invoice(7, journal=self.rem_journal)
        self.royalty._book_royalties_from_invoices(remessa)
        self.rem_journal.is_remessa = True
        self.royalty.last_payment_date = fields.Date.today()

        removed, kept = self.env["account.analytic.line"]._edlab_purge_remessa_accruals()
        self.assertEqual(removed, 0)
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(self._accruals()), 1)
