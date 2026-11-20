# -*- coding: utf-8 -*-
"""Counter sales of a sister company are charged back like its invoices.

17/11/2026: "O EdLab vende e a HE que controla os contratos." The fair
counter is EdLab's; the contract is Hedra's. 80 copies x R$ 10,00 at 7% =
R$ 56,00 accrued on Hedra's contract, so R$ 56,00 charged to EdLab."""
from datetime import datetime, time, timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_pos")
class TestPosIntercompany(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.company_he = cls.env.company
        cls.company_el = cls.env["res.company"].create(
            {"name": "Edlab Press (pos interco test)"})
        cls.env["account.chart.template"].try_loading(
            cls.company_he.chart_template, company=cls.company_el,
            install_demo=False)
        cls.env.user.company_ids |= cls.company_el
        cls.company_he.contract_interco_source_company_ids = cls.company_el
        cls.company_he.contract_interco_markup = 0.0
        cls.author = cls.env["res.partner"].create({"name": "Autora Interco"})
        cls.book = cls.env["product.template"].create({
            "name": "Livro da Feira", "type": "consu", "list_price": 10.0,
            "available_in_pos": True, "taxes_id": [(6, 0, [])]})
        cls.contract = cls.env["edlab.contract"].create({
            "company_id": cls.company_he.id,
            "signature_date": today - timedelta(days=30),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id, "product_id": cls.book.id,
                "tier_ids": [(0, 0, {"qty_from": 0, "qty_to": 0, "percentage": 7.0})],
            })],
        })
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()
        cls.account = cls.royalty.analytic_account_id

    def _counter_sale(self, company, qty):
        env = self.env(context=dict(self.env.context,
                                    allowed_company_ids=[company.id]))
        config = env["pos.config"].create(
            {"name": "Balcão %s" % company.name, "company_id": company.id})
        session = env["pos.session"].create({"config_id": config.id})
        session.action_pos_session_open()
        subtotal = qty * 10.0
        return env["pos.order"].create({
            "session_id": session.id, "company_id": company.id,
            "date_order": datetime.combine(fields.Date.today(), time(15, 0)),
            "lines": [(0, 0, {
                "product_id": self.book.product_variant_id.id, "qty": qty,
                "price_unit": 10.0, "price_subtotal": subtotal,
                "price_subtotal_incl": subtotal})],
            "amount_total": subtotal, "amount_tax": 0.0,
            "amount_paid": subtotal, "amount_return": 0.0, "state": "paid",
        })

    def _pair(self):
        return self.env["account.move"].sudo().search([
            ("edlab_is_interco_invoice", "=", True),
            ("company_id", "=", self.company_he.id),
            ("edlab_interco_source_company_id", "=", self.company_el.id),
        ])

    def _accrual(self):
        return self.env["account.analytic.line"].sudo().search([
            ("account_id", "=", self.account.id),
            ("edlab_source_pos_line_id", "!=", False)])

    def test_sister_counter_sale_is_charged(self):
        """Happy path: EdLab's counter sale lands on the draft pair."""
        self._counter_sale(self.company_el, 80)
        self.royalty._book_royalties_from_invoices(self.env["account.move"])
        accrual = self._accrual()
        self.assertEqual(accrual.edlab_source_company_id, self.company_el)
        self.assertAlmostEqual(accrual.amount, -56.0, places=2)
        pair = self._pair()
        self.assertEqual(len(pair), 1)
        self.assertEqual(pair.state, "draft")
        self.assertAlmostEqual(pair.amount_untaxed, 56.0, places=2)

    def test_own_counter_sale_is_not_charged(self):
        """Edge: Hedra's own counter accrues but never invoices itself."""
        self._counter_sale(self.company_he, 10)
        self.royalty._book_royalties_from_invoices(self.env["account.move"])
        self.assertEqual(self._accrual().edlab_source_company_id, self.company_he)
        self.assertFalse(self._pair())

    def test_unconfigured_sister_does_not_accrue(self):
        """Error path: a company not listed as a royalty source neither
        accrues nor gets charged (the intercompany domain rules the PoS too)."""
        self.company_he.contract_interco_source_company_ids = False
        self._counter_sale(self.company_el, 10)
        self.royalty._book_royalties_from_invoices(self.env["account.move"])
        self.assertFalse(self._accrual())
        self.assertFalse(self._pair())
