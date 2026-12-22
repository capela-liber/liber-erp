# -*- coding: utf-8 -*-
"""PTAX: leitura do boletim, gravação das taxas, conversão e a regra do fim
de semana. A rede do Banco Central é simulada; o ORM é o de verdade."""
from datetime import date
from unittest.mock import patch

import requests

from odoo.tests import TransactionCase, tagged

from odoo.addons.liber_currency_ptax.models.res_currency import (
    LAST_SUCCESS_KEY, CHANNEL_KEY, ptax_closing_rates)

MODULE = "odoo.addons.liber_currency_ptax.models.res_currency"
SUPPORTED = ["AUD", "CAD", "CHF", "DKK", "EUR", "GBP", "JPY", "NOK", "SEK", "USD"]
# Two business days of EUR: abertura, intermediário and fechamento on the 7th,
# no fechamento yet on the 8th (its last bulletin must stand in).
EUR_DAYS = [
    {"cotacaoVenda": 6.17910, "dataHoraCotacao": "2026-12-07 10:12:29.0",
     "tipoBoletim": "Abertura"},
    {"cotacaoVenda": 6.16170, "dataHoraCotacao": "2026-12-07 13:08:17.7",
     "tipoBoletim": "Fechamento"},
    {"cotacaoVenda": 6.20010, "dataHoraCotacao": "2026-12-07 11:06:05.2",
     "tipoBoletim": "Intermediário"},
    {"cotacaoVenda": 6.25280, "dataHoraCotacao": "2026-12-08 10:06:12.2",
     "tipoBoletim": "Abertura"},
    {"cotacaoVenda": 6.27550, "dataHoraCotacao": "2026-12-08 11:07:17.7",
     "tipoBoletim": "Intermediário"},
]


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("HTTP %s" % self.status_code)

    def json(self):
        return self.payload


def fake_bcb(days=None, fail=False):
    """A stand-in for requests.get: Moedas lists the BCB codes; every quoted
    currency answers `days` (EUR's two days by default)."""
    def get(url, params=None, timeout=None):  # noqa: ARG001
        if fail:
            raise requests.ConnectionError("BCB fora do ar")
        if url.endswith("/Moedas"):
            return FakeResponse({"value": [{"simbolo": c} for c in SUPPORTED]})
        return FakeResponse({"value": EUR_DAYS if days is None else days})
    return get


@tagged("post_install", "-at_install", "liber_currency_ptax")
class TestPtax(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The warnings are translated: pin the language so the assertions do
        # not depend on the test user's (the testing base runs pt_BR).
        cls.env = cls.env(context=dict(cls.env.context, lang="en_US"))
        cls.Currency = cls.env["res.currency"]
        cls.Rate = cls.env["res.currency.rate"]
        cls.brl = cls.env.ref("base.BRL")
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True
        # Other foreign currencies may be active (a company's, even): the
        # fake BCB answers them too, and the assertions look at EUR only.
        cls.Rate.search([("currency_id", "=", cls.eur.id)]).unlink()
        cls.channel = cls.env["discuss.channel"].create({
            "name": "PTAX test admins", "channel_type": "channel"})
        cls.env["ir.config_parameter"].sudo().set_param(
            CHANNEL_KEY, "PTAX test admins")
        cls.env["ir.config_parameter"].sudo().set_param(LAST_SUCCESS_KEY, False)

    def _eur_rates(self):
        return self.Rate.search([
            ("currency_id", "=", self.eur.id)], order="name")

    def _run_cron_on(self, day, **bcb):
        with patch.object(type(self.Currency), "_ptax_today",
                          lambda self_: day), \
                patch(MODULE + "._bcb_http_get", side_effect=fake_bcb(**bcb)) as get:
            self.Currency._cron_ptax_weekend()
        return get

    def _channel_texts(self):
        return self.channel.message_ids.mapped("body")

    # -- the bulletin -------------------------------------------------------
    def test_closing_bulletin_wins_and_last_bulletin_stands_in(self):
        rates = ptax_closing_rates(EUR_DAYS)
        self.assertEqual(rates, {date(2026, 12, 7): 6.16170,
                                 date(2026, 12, 8): 6.27550})

    def test_empty_or_broken_items_are_ignored(self):
        self.assertEqual(ptax_closing_rates([{}, {"cotacaoVenda": 5.0}]), {})

    # -- recording ----------------------------------------------------------
    def test_update_records_global_rates_as_inverse_of_ptax(self):
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb()):
            summary = self.Currency._ptax_update(date_to=date(2026, 12, 12))
        rates = self._eur_rates()
        self.assertEqual(summary["created"]["EUR"], 2)
        self.assertEqual(rates.mapped("name"),
                         [date(2026, 12, 7), date(2026, 12, 8)])
        self.assertFalse(rates.company_id, "PTAX is the same for every company")
        self.assertAlmostEqual(rates[0].rate, 1 / 6.16170, places=10)

    def test_update_is_idempotent_and_keeps_a_rate_typed_by_hand(self):
        self.Rate.create({"currency_id": self.eur.id, "company_id": False,
                          "name": date(2026, 12, 7), "rate": 0.2})
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb()):
            self.Currency._ptax_update(date_to=date(2026, 12, 12))
            summary = self.Currency._ptax_update(date_to=date(2026, 12, 12))
        self.assertEqual(summary["created"]["EUR"], 0)
        rates = self._eur_rates()
        self.assertEqual(len(rates), 2)
        self.assertEqual(rates[0].rate, 0.2, "the hand-typed rate wins")

    def test_converts_for_every_brl_company(self):
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb()):
            self.Currency._ptax_update(date_to=date(2026, 12, 12))
        companies = self.env["res.company"].search(
            [("currency_id", "=", self.brl.id)], limit=2)
        self.assertTrue(companies)
        for company in companies:
            euros = self.brl._convert(616.17, self.eur, company,
                                      date(2026, 12, 7))
            self.assertAlmostEqual(euros, 100.0, places=2, msg=company.name)

    def test_currency_the_bcb_does_not_quote_is_skipped(self):
        ars = self.env.ref("base.ARS")
        ars.active = True
        before = self.Rate.search_count([("currency_id", "=", ars.id)])
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb()):
            summary = self.Currency._ptax_update(date_to=date(2026, 12, 12))
        self.assertIn("ARS", summary["unsupported"])
        self.assertEqual(
            self.Rate.search_count([("currency_id", "=", ars.id)]), before)

    def test_a_week_without_quotation_is_an_error(self):
        from odoo.addons.liber_currency_ptax.models.res_currency import PtaxError
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb(days=[])):
            with self.assertRaises(PtaxError):
                self.Currency._ptax_update(date_to=date(2026, 12, 12))

    def test_brl_with_a_rate_of_its_own_is_refused(self):
        from odoo.addons.liber_currency_ptax.models.res_currency import PtaxError
        self.Rate.create({"currency_id": self.brl.id, "company_id": False,
                          "name": date(2026, 1, 2), "rate": 0.18})
        with self.assertRaises(PtaxError):
            self.Currency._ptax_update(date_to=date(2026, 12, 12))

    # -- the weekend rule ---------------------------------------------------
    def test_saturday_fetches_and_marks_success(self):
        self._run_cron_on(date(2026, 12, 12))   # a Saturday
        self.assertEqual(len(self._eur_rates()), 2)
        self.assertEqual(self.Currency._ptax_last_success(), date(2026, 12, 12))
        self.assertFalse(self._channel_texts())

    def test_weekday_does_nothing(self):
        get = self._run_cron_on(date(2026, 12, 9))   # a Wednesday
        get.assert_not_called()
        self.assertFalse(self._eur_rates())

    def test_saturday_failure_warns_and_sunday_retries(self):
        self._run_cron_on(date(2026, 12, 12), fail=True)
        texts = self._channel_texts()
        self.assertEqual(len(texts), 1)
        self.assertIn("Sunday", texts[0])
        self._run_cron_on(date(2026, 12, 13))   # Sunday retries and succeeds
        self.assertEqual(len(self._eur_rates()), 2)
        self.assertEqual(self.Currency._ptax_last_success(), date(2026, 12, 13))

    def test_sunday_does_not_refetch_after_a_good_saturday(self):
        self._run_cron_on(date(2026, 12, 12))
        get = self._run_cron_on(date(2026, 12, 13))
        get.assert_not_called()

    def test_monday_warns_when_the_weekend_recorded_nothing(self):
        self.env["ir.config_parameter"].sudo().set_param(
            LAST_SUCCESS_KEY, "2026-12-05")
        get = self._run_cron_on(date(2026, 12, 14))   # a Monday
        get.assert_not_called()
        texts = self._channel_texts()
        self.assertEqual(len(texts), 1)
        self.assertIn("05/12/2026", texts[0])

    def test_monday_is_quiet_after_a_good_weekend(self):
        self._run_cron_on(date(2026, 12, 12))
        self._run_cron_on(date(2026, 12, 14))
        self.assertFalse(self._channel_texts())

    def test_button_reports_failure_as_a_red_toast(self):
        with patch(MODULE + "._bcb_http_get", side_effect=fake_bcb(fail=True)):
            action = self.Currency.action_ptax_update()
        self.assertEqual(action["params"]["type"], "danger")
        self.assertFalse(self.Currency._ptax_last_success())
