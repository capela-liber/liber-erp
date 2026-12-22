# -*- coding: utf-8 -*-
"""Special sales: discount above the minimum, against the COVER price.

Decided 14/12/2026: a sale is special when its discount, measured against
the product's sales price (the cover), is strictly ABOVE the company's
minimum -- a R$ 100 book sold at R$ 5 is 95% off even when the invoice line
says "0% discount". A special sale pays the contract's HIGHEST percentage
(10% in a 4%-up-to-1000 / 10%-after contract, whatever the tier), on the
net invoiced amount. Channels listed narrow it; no channel means any.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_analytics")
class TestSpecialSales(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        Team = cls.env["crm.team"]
        cls.governo = Team.create({"name": "Governo (teste DA)"})
        cls.livraria = Team.create({"name": "Livraria (teste DA)"})
        cls.author = cls.env["res.partner"].create({"name": "Autora Especial"})
        cls.customer = cls.env["res.partner"].create({"name": "Cliente Especial"})
        cls.book = cls.env["product.template"].create({
            "name": "Livro de Capa Cem", "type": "consu", "list_price": 100.0})
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=30),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id,
                "product_id": cls.book.id,
                "on_sales_price": True,
                "tier_ids": [
                    (0, 0, {"qty_from": 0, "qty_to": 1000, "percentage": 4.0}),
                    (0, 0, {"qty_from": 1001, "qty_to": 0, "percentage": 10.0}),
                ],
            })],
        })
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()
        cls.company = cls.env.company
        cls.company.write({
            "contract_special_sales_team_ids": [(6, 0, cls.governo.ids)],
            "contract_special_min_discount": 50.0,
        })

    def _sell(self, qty, price, team=None, discount=0.0):
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "team_id": team.id if team else False,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty, "price_unit": price, "discount": discount,
                "tax_ids": [(5, 0, 0)],
            })],
        })
        move.action_post()
        self.royalty._book_royalties_from_invoices(move)
        accrual = self.env["account.analytic.line"].search([
            ("edlab_source_move_line_id", "in", move.invoice_line_ids.ids)])
        self.assertEqual(len(accrual), 1)
        return accrual

    def test_cover_discount_above_minimum_pays_highest_on_net(self):
        """Happy path: R$ 100 book sold at R$ 5 with "0% discount" to the
        Governo is 95% off -- special: 10% (not the 4% tier) of R$ 10."""
        accrual = self._sell(2, 5.0, self.governo)
        self.assertTrue(accrual.edlab_is_special_sale)
        self.assertEqual(accrual.edlab_royalty_percentage, 10.0)
        self.assertAlmostEqual(accrual.amount, -1.0, places=2)

    def test_line_discount_counts_against_the_cover_too(self):
        """Same 60% off expressed as a line discount: still special."""
        accrual = self._sell(1, 100.0, self.governo, discount=60.0)
        self.assertTrue(accrual.edlab_is_special_sale)
        self.assertAlmostEqual(accrual.amount, -4.0, places=2)  # 10% of 40

    def test_exactly_the_minimum_is_not_special(self):
        """Edge: 50% off is not ABOVE 50% -- ordinary sale, 4% tier on the
        invoiced gross price."""
        accrual = self._sell(1, 50.0, self.governo)
        self.assertFalse(accrual.edlab_is_special_sale)
        self.assertEqual(accrual.edlab_royalty_percentage, 4.0)
        self.assertAlmostEqual(accrual.amount, -2.0, places=2)

    def test_other_channel_is_not_special(self):
        accrual = self._sell(2, 5.0, self.livraria)
        self.assertFalse(accrual.edlab_is_special_sale)
        self.assertEqual(accrual.edlab_royalty_percentage, 4.0)

    def test_no_channel_listed_means_any_channel(self):
        self.company.contract_special_sales_team_ids = [(5, 0, 0)]
        accrual = self._sell(2, 5.0, self.livraria)
        self.assertTrue(accrual.edlab_is_special_sale)
        self.assertEqual(accrual.edlab_royalty_percentage, 10.0)

    def test_rule_off_when_nothing_is_configured(self):
        self.company.write({"contract_special_sales_team_ids": [(5, 0, 0)],
                            "contract_special_min_discount": 0.0})
        accrual = self._sell(2, 5.0, self.governo)
        self.assertFalse(accrual.edlab_is_special_sale)

    def test_channel_with_zero_minimum_keeps_every_sale_special(self):
        """Back-compat: channels listed and minimum 0 -- every sale of the
        channel is special, even at full price."""
        self.company.contract_special_min_discount = 0.0
        accrual = self._sell(1, 100.0, self.governo)
        self.assertTrue(accrual.edlab_is_special_sale)
        self.assertAlmostEqual(accrual.amount, -10.0, places=2)

    def test_special_sales_buttons_list_what_was_booked_special(self):
        special = self._sell(2, 5.0, self.governo)
        ordinary = self._sell(1, 100.0, self.governo)
        Move = self.env["account.move"]
        listed = Move.search(self.company._special_sales_domain())
        self.assertIn(special.edlab_source_move_line_id.move_id, listed)
        self.assertNotIn(ordinary.edlab_source_move_line_id.move_id, listed)
        self.assertEqual(
            Move.search(self.contract._special_sales_domain()),
            special.edlab_source_move_line_id.move_id)

    def test_cover_discount_without_cover_price_falls_back(self):
        """Error-ish case: a product with no cover price cannot be measured;
        the line's own discount is used instead (no division by zero)."""
        item = {"product": self.env["product.product"].create(
                    {"name": "Sem capa", "list_price": 0.0}),
                "quantity": 1.0, "price_subtotal": 10.0, "discount": 70.0}
        self.assertEqual(self.company._edlab_cover_discount(item), 70.0)
