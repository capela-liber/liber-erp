# -*- coding: utf-8 -*-
"""An advance paid in the beneficiary's currency is shown and recovered as
paid: an agent received EUR 800,00, which cost R$ 2.000,00 in 2010.
Converted at the rate of 2026 the reais read EUR 326,42, and the agent would
think the advance was smaller."""
from datetime import date

from odoo import fields
from odoo.tests import tagged

from .test_reports import TestRoyaltyStatement

RATE = 0.163212  # EUR per company unit, PTAX of 17/12/2026


@tagged("post_install", "-at_install", "copyright_reports")
class TestAdvancePaid(TestRoyaltyStatement):
    allow_inherited_tests_method = False

    def setUp(self):
        super().setUp()
        self.eur = self.env.ref("base.EUR")
        self.eur.active = True
        self.eur.rate_ids.unlink()
        self.env["res.currency.rate"].create({
            "currency_id": self.eur.id, "name": date(2010, 1, 1), "rate": RATE,
            "company_id": self.env.company.id})
        self.contract.signature_date = date(2010, 10, 22)
        self.royalty.sudo().last_payment_date = date(2010, 10, 28)
        self.royalty.write({
            "recoupable_advance": 2000.0,
            "edlab_advance_paid_amount": 800.0,
            "edlab_advance_paid_currency_id": self.eur.id,
        })

    def _print(self):
        return self.author.with_context(lang="en_US")._edlab_royalty_statement_print()

    def test_advance_shown_and_recovered_in_euros(self):
        self._sell_and_book(4000)                 # R$ 40.000 @ 10% = R$ 4.000,00
        self.author.edlab_beneficiary_currency_id = self.eur
        st = self._print()
        accrued = self.eur.round(4000.0 * RATE)   # EUR 652,85
        self.assertEqual(st["currency"], self.eur)
        self.assertAlmostEqual(st["accrued"], accrued, places=2)
        self.assertEqual(st["advances"][0]["recoupable"], 800.0)
        self.assertEqual(st["recoupable_advance_total"], 800.0)
        # The royalties do not cover the EUR 800: all of them go to it.
        self.assertAlmostEqual(st["advance_recouped"], accrued, places=2)
        self.assertAlmostEqual(st["total"], 0.0, places=2)
        self.assertAlmostEqual(st["net"], 0.0, places=2)
        self.assertAlmostEqual(st["advance_balance"], 800.0 - accrued, places=2)
        self.assertIn("shown as paid", st["fx_note"])
        html = self.env["ir.actions.report"].with_context(lang="en_US")._render_qweb_html(
            "liber_copyright_contracts_reports.report_royalty_statement",
            self.author.ids)[0].decode()
        self.assertIn("Advance still to recover", html)

    def test_royalties_above_the_advance_pay_the_difference(self):
        self._sell_and_book(10000)                # R$ 100.000 @ 10% = R$ 10.000
        self.author.edlab_beneficiary_currency_id = self.eur
        st = self._print()
        accrued = self.eur.round(10000.0 * RATE)  # EUR 1.632,12
        self.assertAlmostEqual(st["advance_recouped"], 800.0, places=2)
        self.assertAlmostEqual(st["total"], accrued - 800.0, places=2)
        self.assertAlmostEqual(st["net"], st["total"] - st["irrf"], places=2)
        self.assertFalse(st["advance_balance"])

    def test_partly_recovered_advance_keeps_its_share(self):
        """Part of the advance was covered before the last payment: the share
        still open is the same in reais and in euros."""
        self.royalty.sudo().last_payment_date = date(2014, 12, 31)
        self._sell_and_book(500, invoice_date=date(2014, 6, 2))    # R$ 500 before
        self._sell_and_book(100)                                    # R$ 100 now
        left_brl = self.royalty._edlab_advance_left_to_recoup(fields.Date.today())
        self.assertTrue(0.0 < left_brl < 2000.0)
        self.author.edlab_beneficiary_currency_id = self.eur
        st = self._print()
        left_eur = self.eur.round(800.0 * left_brl / 2000.0)
        self.assertAlmostEqual(st["rows"][0]["advance_left"], left_eur, places=2)
        self.assertAlmostEqual(st["advance_recouped"], st["accrued"], places=2)

    def test_other_currency_or_reais_keep_the_converted_advance(self):
        """Paid in euros, printed in reais or in dollars: nothing is fixed,
        and the computation itself never changes."""
        self._sell_and_book(4000)
        raw = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(raw["advances"][0]["recoupable"], 2000.0, places=2)
        self.assertAlmostEqual(raw["advance_recouped"], 2000.0, places=2)
        self.assertAlmostEqual(raw["net"], 4000.0 - 2000.0, places=2)
        printed = self._print()
        self.assertEqual(printed["advances"][0]["recoupable"], 2000.0)
        self.assertNotIn("fx_note", printed)
