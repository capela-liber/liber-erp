# -*- coding: utf-8 -*-
"""The statement's own footer: phone written for people, the royalties
e-mail (direitos@ at a publisher), the site without its scheme and the CNPJ,
separated by bullets. Other documents keep the company's footer."""
from odoo.tests import TransactionCase, tagged

from odoo.addons.liber_copyright_contracts_reports.models.res_company import (
    format_phone_br,
)

REPORT = "liber_copyright_contracts_reports.report_royalty_statement"
PROOF = "liber_copyright_contracts_reports.report_envelope_proof"


@tagged("post_install", "-at_install", "copyright_reports")
class TestStatementFooter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.partner_id.write({
            "phone": "1155550100",
            "website": "https://www.editora.example.com/",
            "vat": "11.222.333/0001-81",
            "country_id": cls.env.ref("base.br").id,
        })
        cls.company.write({
            "email": "comercial@editora.example.com",
            "edlab_statement_email": "direitos@editora.example.com",
            "report_footer": "<p>RODAPE-DA-EMPRESA</p>",
        })
        cls.author = cls.env["res.partner"].create({
            "name": "Lima Barreto", "lang": "en_US"})

    def test_phone_is_written_for_people(self):
        self.assertEqual(format_phone_br("1155550100"), "+55 11 5555-0100")
        self.assertEqual(format_phone_br("(11) 91234-5678"), "+55 11 91234-5678")
        self.assertEqual(format_phone_br("+55 11 5555 0100"), "+55 11 5555-0100")

    def test_phone_that_is_not_brazilian_is_left_as_typed(self):
        self.assertEqual(format_phone_br(" +1 212 555 0100 "), "+1 212 555 0100")
        self.assertEqual(format_phone_br("123"), "123")
        self.assertEqual(format_phone_br(False), "")

    def test_footer_items(self):
        self.assertEqual(self.company._edlab_statement_footer(), [
            "+55 11 5555-0100", "direitos@editora.example.com",
            "www.editora.example.com", "CNPJ 11.222.333/0001-81"])

    def test_empty_statement_email_falls_back_to_the_company(self):
        self.company.edlab_statement_email = False
        self.assertIn("comercial@editora.example.com",
                      self.company._edlab_statement_footer())

    def test_statement_prints_its_footer_instead_of_the_company_one(self):
        html = self.env["ir.actions.report"]._render_qweb_html(
            REPORT, self.author.ids)[0].decode()
        self.assertIn("+55 11 5555-0100 • direitos@editora.example.com • "
                      "www.editora.example.com • CNPJ 11.222.333/0001-81", html)
        self.assertNotIn("RODAPE-DA-EMPRESA", html)

    def test_other_documents_keep_the_company_footer(self):
        """The envelope proof uses the same layout and sets no footer."""
        html = self.env["ir.actions.report"]._render_qweb_html(
            PROOF, self.author.ids)[0].decode()
        self.assertIn("RODAPE-DA-EMPRESA", html)
        self.assertNotIn("direitos@editora.example.com", html)
