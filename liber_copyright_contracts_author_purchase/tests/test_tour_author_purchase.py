# -*- coding: utf-8 -*-
"""Tour da compra de autor, logado como COMERCIAL com Faturamento (o perfil
de quem vende ao autor, sem o app de contratos) -- não admin."""
from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import AuthorPurchaseCommon

LOGIN = "compra_autor_tour"


@tagged("post_install", "-at_install", "copyright_author_purchase")
class TestAuthorPurchaseTour(AuthorPurchaseCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_author()
        cls.env["res.users"].create({
            "name": "Comercial do tour", "login": LOGIN, "password": LOGIN,
            "lang": "en_US",
            "group_ids": [
                Command.link(cls.env.ref("base.group_user").id),
                Command.link(cls.env.ref("sales_team.group_sale_salesman").id),
                Command.link(cls.env.ref("account.group_account_invoice").id),
            ],
        })

    def test_commercial_sells_to_the_author_on_an_invoice(self):
        self.start_tour(
            "/odoo/action-account.action_move_out_invoice_type/new",
            "copyright_author_purchase_tour", login=LOGIN)
        invoice = self.env["account.move"].search(
            [("partner_id", "=", self.author.id), ("move_type", "=", "out_invoice")])
        self.assertEqual(len(invoice), 1)
        self.assertTrue(invoice.edlab_author_purchase)
        self.assertEqual(invoice.invoice_line_ids.discount, 50.0)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertAlmostEqual(self.author._edlab_purchase_pending(self.company), 50.0)
