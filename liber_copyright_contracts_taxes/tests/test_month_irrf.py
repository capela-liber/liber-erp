# -*- coding: utf-8 -*-
"""An author with two contracts paid in the same month: the IRRF is due on
the month's total, so the bills together withhold what the statement shows
(taxed one contract at a time, the bills withheld less than the
statement said)."""
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_taxes")
class TestMonthIrrf(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        gov = cls.env["res.partner"].create({"name": "Receita Federal (teste)"})
        irrf_account = cls.env["account.account"].create({
            "name": "IRRF a recolher (teste)", "code": "IRRFM01",
            "account_type": "liability_current",
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.company.write({
            "contract_tax_partner_id": gov.id,
            "contract_tax_account_id": irrf_account.id,
        })
        cls.author = cls.env["res.partner"].create({"name": "Hesíodo de Ascra"})
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Cliente"})
        cls.book_a = cls._book("Teogonia")
        cls.book_b = cls._book("Trabalhos e dias")
        cls.contract_a = cls._contract(cls.book_a)
        cls.contract_b = cls._contract(cls.book_b)
        cls.Irrf = cls.env["edlab.irrf.table"]

    @classmethod
    def _book(cls, name):
        return cls.env["product.template"].create({
            "name": name, "type": "consu", "list_price": 100.0,
            "invoice_policy": "order", "taxes_id": [Command.clear()],
        })

    @classmethod
    def _contract(cls, book):
        today = fields.Date.today()
        contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=60),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [Command.create({
                "partner_id": cls.author.id,
                "product_id": book.id,
                "tier_ids": [Command.create({
                    "qty_from": 0, "qty_to": 0, "percentage": 10.0})],
            })],
        })
        contract.action_validate()
        contract.royalty_line_ids.action_create_analytic_account()
        return contract

    def _sell(self, book, contract, copies):
        """`copies` x R$ 100, paid: 10% of it accrues to the author."""
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": book.product_variant_id.id,
                "quantity": copies, "price_unit": 100.0,
                "tax_ids": [Command.clear()],
            })],
        })
        move.action_post()
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=move.ids,
        ).create({})._create_payments()
        contract.action_fill_royalty_lines()

    def _bills(self):
        return (self.contract_a | self.contract_b).edlab_bill_ids.filtered(
            lambda b: b.state != "cancel")

    @staticmethod
    def _withheld(bills):
        return -sum(bills.invoice_line_ids.filtered(
            "edlab_irrf_withholding").mapped("price_subtotal"))

    def test_two_contracts_withhold_the_tax_of_the_month_total(self):
        self._sell(self.book_a, self.contract_a, 1000)  # R$ 10.000 of royalties
        self._sell(self.book_b, self.contract_b, 500)   # R$ 5.000
        (self.contract_a | self.contract_b).action_generate_royalty_bills()
        bills = self._bills()
        self.assertEqual(len(bills), 2)
        today = fields.Date.today()
        on_total = self.Irrf._irrf_for_partner(self.author, 15000.0, today)
        one_by_one = (self.Irrf._irrf_for_partner(self.author, 10000.0, today)
                      + self.Irrf._irrf_for_partner(self.author, 5000.0, today))
        self.assertGreater(on_total, one_by_one)
        self.assertAlmostEqual(self._withheld(bills), on_total, places=2)
        # Split by gross: both contracts bear the same effective rate,
        # whatever order the bills were generated in.
        for bill in bills:
            gross = sum(bill.invoice_line_ids.filtered(
                "edlab_royalty_line_id").mapped("price_subtotal"))
            self.assertAlmostEqual(
                self._withheld(bill), on_total * gross / 15000.0, delta=0.01)
        # The tax bill carries the same total.
        tax_bill = bills.edlab_tax_move_id
        self.assertEqual(len(tax_bill), 1)
        self.assertAlmostEqual(sum(tax_bill.invoice_line_ids.filtered(
            lambda l: l.edlab_tax_source_move_id in bills).mapped("price_subtotal")),
            on_total, places=2)
        # ... and the bills pay what the statement promises.
        st = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(st["irrf"], on_total, places=2)
        self.assertAlmostEqual(sum(bills.mapped("amount_total")), st["net"], places=2)

    def test_cancelled_bill_of_the_month_does_not_count(self):
        self._sell(self.book_a, self.contract_a, 1000)
        self.contract_a.action_generate_royalty_bills()
        first = self._bills()
        first.button_cancel()
        self._sell(self.book_b, self.contract_b, 500)
        self.contract_b.action_generate_royalty_bills()
        second = self._bills()
        self.assertEqual(len(second), 1)
        self.assertAlmostEqual(
            self._withheld(second),
            self.Irrf._irrf_for_partner(self.author, 5000.0, fields.Date.today()),
            places=2)

    def test_bill_of_a_later_run_takes_what_is_left_of_the_month(self):
        """A bill already issued this month keeps its tax; the next one
        withholds the month's tax minus it."""
        today = fields.Date.today()
        self._sell(self.book_a, self.contract_a, 1000)
        self.contract_a.action_generate_royalty_bills()
        first = self._bills()
        first_tax = self._withheld(first)
        self.assertAlmostEqual(
            first_tax, self.Irrf._irrf_for_partner(self.author, 10000.0, today), places=2)
        self._sell(self.book_b, self.contract_b, 500)
        self.contract_b.action_generate_royalty_bills()
        self.assertAlmostEqual(self._withheld(first), first_tax, places=2)
        on_total = self.Irrf._irrf_for_partner(self.author, 15000.0, today)
        self.assertAlmostEqual(self._withheld(self._bills()), on_total, places=2)

    def test_exempt_author_gets_no_withholding_on_any_bill(self):
        self.author.edlab_irrf_mode = "none"
        self._sell(self.book_a, self.contract_a, 1000)
        self._sell(self.book_b, self.contract_b, 500)
        (self.contract_a | self.contract_b).action_generate_royalty_bills()
        self.assertEqual(self._withheld(self._bills()), 0.0)

    def test_irrf_lines_carry_the_configured_product(self):
        """The IRRF lines are labelled with the company's IRRF product, and
        the product's own expense account never replaces the IRRF liability
        account (tax bill lines came without product)."""
        other_expense = self.env["account.account"].create({
            "name": "Despesa do produto (teste)", "code": "IRRFM02",
            "account_type": "expense",
            "company_ids": [Command.link(self.company.id)],
        })
        product = self.env["product.product"].create({
            "name": "Impostos :: Direitos autorais :: IRRF (teste)",
            "type": "service",
            "property_account_expense_id": other_expense.id,
            "supplier_taxes_id": [Command.clear()],
        })
        self.company.contract_tax_product_id = product
        self._sell(self.book_a, self.contract_a, 1000)
        self._sell(self.book_b, self.contract_b, 500)
        (self.contract_a | self.contract_b).action_generate_royalty_bills()
        bills = self._bills()
        withheld = bills.invoice_line_ids.filtered("edlab_irrf_withholding")
        tax_lines = bills.edlab_tax_move_id.invoice_line_ids.filtered(
            lambda l: l.edlab_tax_source_move_id in bills)
        self.assertTrue(withheld and tax_lines)
        irrf_account = self.company.contract_tax_account_id
        for line in withheld | tax_lines:
            self.assertEqual(line.product_id, product)
            self.assertEqual(line.account_id, irrf_account)
            self.assertFalse(line.tax_ids)
        # Labels and amounts are the module's, not the product's.
        self.assertTrue(all(l.name.startswith("IRRF") for l in tax_lines))
        self.assertAlmostEqual(
            self._withheld(bills), sum(tax_lines.mapped("price_subtotal")),
            places=2)

    def test_irrf_lines_without_product_when_none_configured(self):
        self.assertFalse(self.company.contract_tax_product_id)
        self._sell(self.book_a, self.contract_a, 1000)
        self.contract_a.action_generate_royalty_bills()
        bills = self._bills()
        lines = (bills.invoice_line_ids.filtered("edlab_irrf_withholding")
                 | bills.edlab_tax_move_id.invoice_line_ids.filtered(
                     lambda l: l.edlab_tax_source_move_id in bills))
        self.assertTrue(lines)
        self.assertFalse(lines.product_id)
        self.assertEqual(lines.account_id, self.company.contract_tax_account_id)
