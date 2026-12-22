# -*- coding: utf-8 -*-
"""PTAX do Banco Central como taxa de câmbio do Odoo.

A PTAX é a referência oficial para remessas ao exterior. O Banco Central
publica, por dia útil, boletins de abertura, intermediários e um de
fechamento; o que vale é a cotação de VENDA do fechamento.

No Odoo, `res.currency.rate.rate` é "unidades da moeda por 1 unidade da moeda
da empresa" (BRL tem taxa 1). PTAX de venda do euro a R$ 6,16 vira
rate = 1 / 6,16 para o EUR.
"""
import logging
from datetime import date, datetime, timedelta

import pytz
import requests

from odoo import _, api, fields, models
from odoo.tools import html_escape

_logger = logging.getLogger(__name__)

BCB_BASE = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"
BCB_TIMEOUT = 30
BRAZIL_TZ = pytz.timezone("America/Sao_Paulo")
LAST_SUCCESS_KEY = "liber_currency_ptax.last_success"
CHANNEL_KEY = "liber_currency_ptax.channel_name"
DEFAULT_CHANNEL = "Administrators"
# How far back each fetch looks: a full week plus the weekend before it, so
# a Saturday run also fills a Friday holiday of the week before.
LOOKBACK_DAYS = 10


def _bcb_http_get(url, params, timeout):
    """The one call that leaves the server: tests replace THIS, never
    `requests.get` itself (the test server speaks HTTP through it too)."""
    return requests.get(url, params=params, timeout=timeout)


class PtaxError(Exception):
    """The BCB could not be read (network, HTTP status or payload)."""


def ptax_closing_rates(values):
    """Reduce the BCB `value` list to {date: sell quotation}, one per day.

    The closing bulletin ("Fechamento") wins; a day without one keeps its
    last bulletin, so a late closing never leaves the day empty."""
    by_day = {}
    for item in values:
        stamp = item.get("dataHoraCotacao") or ""
        sell = item.get("cotacaoVenda")
        if not stamp or not sell:
            continue
        day = datetime.strptime(stamp[:10], "%Y-%m-%d").date()
        closing = item.get("tipoBoletim") == "Fechamento"
        current = by_day.get(day)
        if (current is None
                or (closing and not current[1])
                or (closing == current[1] and stamp >= current[2])):
            by_day[day] = (float(sell), closing, stamp)
    return {day: sell for day, (sell, _closing, _stamp) in by_day.items()}


class ResCurrency(models.Model):
    _inherit = "res.currency"

    # ------------------------------------------------------------------
    # BCB access (the only place that talks to the network)
    # ------------------------------------------------------------------
    @api.model
    def _ptax_get(self, path, params):
        url = "%s/%s" % (BCB_BASE, path)
        try:
            response = _bcb_http_get(
                url, dict(params, **{"$format": "json"}), BCB_TIMEOUT)
            response.raise_for_status()
            return response.json().get("value") or []
        except (requests.RequestException, ValueError) as error:
            raise PtaxError(str(error)) from error

    @api.model
    def _ptax_supported_codes(self):
        return {item.get("simbolo") for item in self._ptax_get("Moedas", {})}

    @api.model
    def _ptax_fetch(self, code, date_from, date_to):
        values = self._ptax_get(
            "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
            "dataFinalCotacao=@dataFinalCotacao)",
            {
                "@moeda": "'%s'" % code,
                "@dataInicial": "'%s'" % date_from.strftime("%m-%d-%Y"),
                "@dataFinalCotacao": "'%s'" % date_to.strftime("%m-%d-%Y"),
            },
        )
        return ptax_closing_rates(values)

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------
    @api.model
    def _ptax_today(self):
        """Today in Brazil (the cron user has no timezone of its own)."""
        return datetime.now(BRAZIL_TZ).date()

    @api.model
    def _ptax_currencies(self):
        """Every active currency but the real.

        The PTAX is "reais per unit", so the real is the base (rate 1) and
        each other currency gets 1/PTAX -- even one that is some company's
        currency: Odoo converts by the RATIO of two rates, so a USD company
        still converts right. That only holds while the real itself has no
        global rate other than 1; if it has, refuse rather than mix bases."""
        brl = self.env.ref("base.BRL")
        odd = self.env["res.currency.rate"].sudo().search([
            ("currency_id", "=", brl.id), ("company_id", "=", False),
            ("rate", "!=", 1.0),
        ], limit=1)
        if odd:
            raise PtaxError(_(
                "The real (BRL) has a global exchange rate other than 1 "
                "(%(day)s): the PTAX needs the real as the base currency.",
                day=odd.name))
        return self.sudo().search([("active", "=", True)]) - brl

    @api.model
    def _ptax_update(self, date_to=None):
        """Record the PTAX of every active foreign currency up to `date_to`.

        Returns a summary dict. Raises PtaxError when the BCB cannot be read
        or a quoted currency comes back with no rate in the whole window
        (a week without a single quotation is a failure, not a holiday).
        Currencies the BCB does not quote are skipped and reported."""
        date_to = date_to or self._ptax_today()
        date_from = date_to - timedelta(days=LOOKBACK_DAYS)
        currencies = self._ptax_currencies()
        supported = self._ptax_supported_codes() if currencies else set()
        Rate = self.env["res.currency.rate"].sudo()
        created = {}
        unsupported = []
        empty = []
        for currency in currencies:
            if currency.name not in supported:
                unsupported.append(currency.name)
                continue
            rates = self._ptax_fetch(currency.name, date_from, date_to)
            if not rates:
                empty.append(currency.name)
                continue
            # Global rates (company_id False): the PTAX is the same for every
            # company, and Odoo reads a company-less rate for all of them.
            existing = set(Rate.search([
                ("currency_id", "=", currency.id),
                ("company_id", "=", False),
                ("name", "in", list(rates)),
            ]).mapped("name"))
            vals = [
                {
                    "currency_id": currency.id,
                    "company_id": False,
                    "name": day,
                    "rate": 1.0 / sell,
                }
                for day, sell in sorted(rates.items())
                if day not in existing and sell > 0
            ]
            if vals:
                Rate.create(vals)
            created[currency.name] = len(vals)
        if empty:
            raise PtaxError(_(
                "The BCB returned no PTAX for %(codes)s between %(start)s and "
                "%(end)s.", codes=", ".join(sorted(empty)),
                start=date_from, end=date_to))
        return {"created": created, "unsupported": sorted(unsupported),
                "date_from": date_from, "date_to": date_to}

    def _ptax_summary_text(self, summary):
        parts = ["%s: %s" % (code, count)
                 for code, count in sorted(summary["created"].items())]
        text = _("PTAX rates recorded: %s.", ", ".join(parts) or _("none"))
        if summary["unsupported"]:
            text += " " + _("Not quoted by the BCB: %s.",
                            ", ".join(summary["unsupported"]))
        return text

    # ------------------------------------------------------------------
    # Button
    # ------------------------------------------------------------------
    def action_ptax_update(self):
        """Fetch now, from the currency list. Errors become a red toast."""
        try:
            summary = self._ptax_update()
        except PtaxError as error:
            return self._ptax_toast(
                _("Could not read the PTAX from the Banco Central: %s", error),
                "danger")
        self._ptax_mark_success()
        return self._ptax_toast(self._ptax_summary_text(summary), "success")

    def _ptax_toast(self, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("PTAX"),
                "message": message,
                "type": kind,
                "sticky": kind == "danger",
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    # ------------------------------------------------------------------
    # Cron: only the weekend works
    # ------------------------------------------------------------------
    @api.model
    def _ptax_last_success(self):
        value = self.env["ir.config_parameter"].sudo().get_param(LAST_SUCCESS_KEY)
        return fields.Date.to_date(value) if value else None

    @api.model
    def _ptax_mark_success(self):
        self.env["ir.config_parameter"].sudo().set_param(
            LAST_SUCCESS_KEY, fields.Date.to_string(self._ptax_today()))

    @api.model
    def _cron_ptax_weekend(self):
        """Saturday fetches; Sunday retries if Saturday did not succeed;
        Monday warns if the weekend recorded nothing. Other days: nothing.

        "Did not succeed" is read from the last success date, so a Saturday
        when the server was down counts the same as a Saturday that failed."""
        today = self._ptax_today()
        weekday = today.weekday()  # Monday 0 ... Sunday 6
        last = self._ptax_last_success()
        if weekday in (5, 6):
            saturday = today - timedelta(days=weekday - 5)
            if weekday == 6 and last and last >= saturday:
                return
            try:
                summary = self._ptax_update(date_to=today)
            except PtaxError as error:
                _logger.warning("PTAX fetch failed: %s", error)
                retry = _("Sunday will try again.") if weekday == 5 else _(
                    "Nothing else will try before next Saturday: type the "
                    "rate by hand or press Fetch PTAX in Accounting > "
                    "Configuration > Currencies.")
                self._ptax_warn(_(
                    "The PTAX fetch from the Banco Central failed on "
                    "%(day)s: %(error)s. %(retry)s",
                    day=today.strftime("%d/%m/%Y"), error=error, retry=retry))
                return
            self._ptax_mark_success()
            _logger.info("PTAX: %s", self._ptax_summary_text(summary))
        elif weekday == 0:
            saturday = today - timedelta(days=2)
            if not last or last < saturday:
                self._ptax_warn(_(
                    "The PTAX of last week was NOT recorded over the weekend "
                    "(last successful fetch: %(last)s). Exchange rates may be "
                    "stale: press Fetch PTAX in Accounting > Configuration > "
                    "Currencies, or check the cron \"PTAX: weekend exchange "
                    "rates (BCB)\".",
                    last=last.strftime("%d/%m/%Y") if last else _("never")))

    @api.model
    def _ptax_warn(self, message):
        """Post in the administrators channel (falls back to the log)."""
        name = self.env["ir.config_parameter"].sudo().get_param(
            CHANNEL_KEY, DEFAULT_CHANNEL)
        channel = self.env["discuss.channel"].sudo().search([
            ("name", "=", name), ("channel_type", "=", "channel"),
        ], limit=1)
        if not channel:
            _logger.error("PTAX warning (channel %r not found): %s", name, message)
            return
        channel.message_post(
            body=html_escape(message),
            author_id=self.env.ref("base.partner_root").id,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
