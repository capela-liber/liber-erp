# -*- coding: utf-8 -*-
"""O tour da PTAX: o administrador do Faturamento aperta "Buscar PTAX" na
lista de moedas e vê as taxas gravadas. O Banco Central é simulado; o servidor
do tour roda no mesmo processo, então o patch vale para o clique."""
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .test_ptax import MODULE, fake_bcb

LOGIN = "ptax_tour"


@tagged("post_install", "-at_install", "liber_currency_ptax")
class TestPtaxTour(HttpCase):

    def test_ptax_fetch_tour(self):
        eur = self.env.ref("base.EUR")
        eur.active = True
        self.env["res.currency.rate"].search(
            [("currency_id", "=", eur.id)]).unlink()
        company = self.env.company
        self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Financeiro do Tour",
            "login": LOGIN,
            "password": LOGIN,
            "lang": "en_US",
            "company_id": company.id,
            "company_ids": [(6, 0, [company.id])],
            "group_ids": [(4, self.env.ref("base.group_user").id),
                          (4, self.env.ref("account.group_account_manager").id)],
        })
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb()):
            self.start_tour("/odoo", "ptax_fetch_tour", login=LOGIN)
        self.assertEqual(
            self.env["res.currency.rate"].search_count(
                [("currency_id", "=", eur.id)]), 2)
