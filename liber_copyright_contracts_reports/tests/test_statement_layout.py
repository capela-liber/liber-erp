# -*- coding: utf-8 -*-
"""The statement's tables do not take the company layout's table style, and
the document carries its own page-break rules.

Why: the layout's table style
drew vertical rules on every table and a frame as an absolute ``::before``.
Once a table crossed a page, wkhtmltopdf placed that frame over the envelope
address. A row split across two pages also slid under the repeated header,
so it could not be read. The footer ("Total") repeated on
every page, under a partial list.
"""
import re
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

# A <table> without the class that tells the layout to leave it alone.
_STYLED_TABLE = re.compile(r"<table(?![^>]*o_ignore_layout_styling)[^>]*>")


def styled_tables(html):
    """The statement's tables that the company layout would still style."""
    page = html[html.index("edlab-statement"):]
    return _STYLED_TABLE.findall(page)


@tagged("post_install", "-at_install", "copyright_reports")
class TestStatementLayout(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.author = cls.env["res.partner"].create({
            "name": "Lima Barreto", "lang": "en_US"})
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

    def _sell_and_book(self, qty):
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty, "price_unit": 10.0})],
        })
        move.action_post()
        self.royalty._book_royalties_from_invoices(move)

    def _html(self):
        return self.env["ir.actions.report"]._render_qweb_html(
            "liber_copyright_contracts_reports.report_royalty_statement",
            self.author.ids)[0].decode()

    def test_no_table_takes_the_layout_style(self):
        """Beneficiary, summary and royalties: all escape the layout."""
        self._sell_and_book(10)
        html = self._html()
        self.assertIn("Copies sold", html)
        self.assertGreaterEqual(html.count("o_ignore_layout_styling"), 3)
        self.assertEqual(styled_tables(html), [])

    def test_page_break_rules_are_in_the_document(self):
        """Rows are never split, the total prints once, and each section
        keeps its heading with its table."""
        self._sell_and_book(10)
        html = self._html()
        self.assertIn(".edlab-statement tr { page-break-inside: avoid; }", html)
        self.assertIn(".edlab-statement tfoot { display: table-row-group; }", html)
        self.assertIn("page-break-inside: avoid", html.split(".edlab-section {")[1][:80])
        self.assertNotIn("small-caps", html)

    def test_boxed_company_layout_still_leaves_the_tables_alone(self):
        """The layout that drew the frame: the article says boxed, the
        statement's tables do not take it."""
        self.env.company.external_report_layout_id = self.env.ref(
            "web.external_layout_boxed")
        self._sell_and_book(10)
        html = self._html()
        self.assertIn("o_table_boxed", html)
        self.assertEqual(styled_tables(html), [])

    def test_statement_without_royalties_has_no_royalty_table(self):
        """Edge: nothing accrued. The two small tables remain, unstyled."""
        html = self._html()
        self.assertIn("No royalties outstanding.", html)
        self.assertNotIn('edlab-table royalty-table"', html)
        self.assertEqual(styled_tables(html), [])

    def test_helper_flags_a_table_left_to_the_layout(self):
        """The check itself must catch the regression it guards against."""
        html = ('<div class="page edlab-statement">'
                '<table class="table o_ignore_layout_styling"></table>'
                '<table class="table table-sm"></table></div>')
        self.assertEqual(styled_tables(html), ['<table class="table table-sm">'])
        with self.assertRaises(ValueError):
            styled_tables("<table></table>")
