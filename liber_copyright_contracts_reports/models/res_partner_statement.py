# -*- coding: utf-8 -*-
"""What the top of the statement prints: the address for the window, the
beneficiary's data, and how to pay. Kept apart from res_partner.py so the
fields and the printing evolve separately."""
import base64

from odoo import _, fields, models

# Money keys of the statement, top level and inside its row lists: what gets
# converted when the beneficiary is paid in another currency. Modules that
# add money to the statement declare theirs in _edlab_statement_money_keys.
MONEY_KEYS = {
    "accrued", "advance_recouped", "total", "irrf", "net", "special_sales_total",
    "recoupable_advance_total", "non_recoupable_advance_total",
    "base", "amount", "recoupable", "non_recoupable", "amount_total",
    "amount_residual", "nominal", "corrected",
    "advance_left", "advance_recouped", "advance_balance",
}
ROW_LISTS = ("rows", "advances", "special_sales", "bills", "legacy_years")
ROW_DICTS = ("legacy_years_total",)


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _edlab_royalty_statement(self, date_to=None):
        res = super()._edlab_royalty_statement(date_to=date_to)
        res["lang"] = self.env.context.get("lang") or self.lang or "pt_BR"
        res["header"] = self._edlab_statement_header()
        return res

    def _edlab_royalty_statement_print(self, date_to=None):
        """The statement as the beneficiary reads it: every amount in their
        currency. The conversion runs here, AFTER every module has added its
        part to ``_edlab_royalty_statement`` -- done inside that chain, the
        modules loaded later (sales before the system, licences, book
        purchases, the IRRF table) added reais to a statement already in
        euros, and printed them with the euro sign."""
        res = self._edlab_royalty_statement(date_to=date_to)
        self._edlab_convert_statement(res)
        return res

    def _edlab_statement_money_keys(self):
        """(keys, row lists, row dicts) holding money in the statement.
        Extend it in the module that adds the amounts."""
        return set(MONEY_KEYS), set(ROW_LISTS), set(ROW_DICTS)

    def _edlab_convert_statement(self, res):
        """Rewrite every money value of the statement in the beneficiary's
        currency, when it differs from the company's AND a rate exists for
        the period end. Without a rate the statement stays in the company
        currency and says so: a silent conversion at 1:1 would be a lie."""
        self.ensure_one()
        company = self.env.company
        target = self.sudo().edlab_beneficiary_currency_id
        source = res["currency"]
        if not target or target == source:
            return
        date = res.get("date_to") or fields.Date.context_today(self)
        rate_date = max(
            (r.name for r in target.rate_ids if r.name <= date), default=None)
        if not rate_date:
            res["fx_note"] = _(
                "Amounts in %(company)s: no exchange rate for %(currency)s is "
                "on file.", company=source.name, currency=target.name)
            return

        def convert(value):
            return target.round(source._convert(value, target, company, date))

        money_keys, row_lists, row_dicts = self._edlab_statement_money_keys()

        def convert_in(row):
            for key in money_keys & set(row):
                if isinstance(row[key], (int, float)) and not isinstance(row[key], bool):
                    row[key] = convert(row[key])

        convert_in(res)
        for name in row_lists:
            for row in res.get(name) or []:
                convert_in(row)
        for name in row_dicts:
            convert_in(res.get(name) or {})
        fixed = self._edlab_fix_paid_advances(res, target)
        # Not rounded: rounded to the target's cents, 0.163212 printed as
        # "0.1600" and the reader could not redo the conversion.
        unit = source._convert(1.0, target, company, date, round=False)
        res["currency"] = target
        res["fx_note"] = _(
            "Amounts converted from %(source)s to %(target)s at the rate of "
            "%(date)s (1 %(source)s = %(unit).4f %(target)s).",
            source=source.name, target=target.name,
            date=self._edlab_statement_date_label(rate_date), unit=unit)
        if fixed:
            res["fx_note"] += " " + _(
                "Advances paid in %(target)s are shown as paid, not converted "
                "at this rate.", target=target.name)

    def _edlab_fix_paid_advances(self, res, target):
        """Advances paid in the statement's currency count at what was paid
        (EUR 800,00), not at the reais converted at today's rate. The share
        still open is the same in both currencies, so a partly recovered
        advance keeps that share of the amount paid. Returns whether any
        advance was fixed; recomputes the totals that hang on it."""
        def paid(line):
            return bool(line and line.edlab_advance_paid_currency_id == target
                        and line.edlab_advance_paid_amount and line.recoupable_advance)

        rows = res.get("rows") or []
        advances = res.get("advances") or []
        if not any(paid(r.get("line")) for r in rows + advances):
            return False
        for adv in advances:
            if paid(adv.get("line")):
                adv["recoupable"] = target.round(adv["line"].edlab_advance_paid_amount)
        res["recoupable_advance_total"] = target.round(sum(a["recoupable"] for a in advances))
        for row in rows:
            if paid(row["line"]):
                left = target.round(
                    row["line"].edlab_advance_paid_amount * row["advance_left_ratio"])
                row["advance_left"] = left
                row["advance_recouped"] = target.round(min(left, max(row["amount"], 0.0)))
        accrued = res["accrued"]
        recouped = target.round(min(sum(r["advance_recouped"] for r in rows), accrued))
        total = target.round(accrued - recouped)
        # The IRRF was computed on the total in reais: kept in proportion.
        if res["total"]:
            res["irrf"] = target.round(min(res["irrf"] * total / res["total"], total))
        res.update({
            "advance_recouped": recouped,
            "advance_balance": target.round(sum(
                r["advance_left"] - r["advance_recouped"] for r in rows)),
            "total": total,
        })
        self._edlab_statement_net(res, target)
        return True

    def _edlab_statement_net(self, res, currency):
        """What is paid out of the total, recomputed when the total changes
        after the computation (an advance fixed in foreign currency).
        Modules that take more off the net extend it."""
        res["net"] = currency.round(res["total"] - res["irrf"])

    def _edlab_address_lines(self):
        """The postal address in the few lines a window takes: name, street,
        complement, 'CEP city - state', and the country only when abroad."""
        self.ensure_one()
        lines = [self.name or "", self.street or "", self.street2 or ""]
        city = " ".join(part for part in (self.city, self.state_id.code) if part)
        lines.append(" ".join(part for part in (self.zip, city) if part))
        country = self.country_id
        if country and country != self.env.company.country_id:
            lines.append(country.name)
        return [line.strip() for line in lines if line and line.strip()]

    def _edlab_statement_header(self):
        """Address lines, window geometry, the identification rows and the
        payment rows the statement prints at the top.

        Sensitive fields (marital status, education, race) are manager-only;
        the statement is printed by any contracts user, so they are read as
        sudo here -- the print is the declared purpose of the data.
        """
        self.ensure_one()
        company = self.env.company
        me = self.sudo()
        def selection(record, field):
            """The translated label of a selection value, '' when unset."""
            value = record[field]
            return dict(record._fields[field]._description_selection(
                self.env)).get(value, "") if value else ""
        if me.is_company:
            identification = [
                (_("Legal name"), me.name),
                (_("Trade name"), me.edlab_trade_name if "edlab_trade_name" in me._fields else ""),
                (_("CNPJ"), me.vat),
                (_("State registration"), me.nfe_inscricao_estadual
                 if "nfe_inscricao_estadual" in me._fields else ""),
                (_("Municipal registration"), me.edlab_municipal_registration),
                (_("Collaborator"), me.edlab_legal_representative_id.name),
                (_("Head office"), ", ".join(me._edlab_address_lines()[1:])),
            ]
        else:
            birth = ""
            if me.edlab_birthdate:
                birth = me.edlab_birthdate.strftime("%d/%m/%Y")
                if me.edlab_birth_place:
                    birth += " (%s)" % me.edlab_birth_place
            identification = [
                (_("Full name"), me.name),
                (_("CPF"), me.vat),
                (_("RG"), me.edlab_rg),
                (_("PIS"), me.edlab_pis),
                (_("Birth"), birth),
                (_("Nationality"), me.edlab_nationality),
                (_("Marital status"), selection(me, "edlab_marital_status")),
                (_("Education"), selection(me, "edlab_education")),
                (_("Race/color"), selection(me, "edlab_race")),
                (_("Address"), ", ".join(me._edlab_address_lines()[1:])),
            ]
        identification.append((_("E-mail"), me.email))
        payment = []
        bank = me.bank_ids.sorted(lambda b: (not b.edlab_prefer_pix, b.sequence, b.id))[:1]
        if bank:
            pix = bank._edlab_pix_label()
            if bank.edlab_prefer_pix and pix:
                payment.append((_("Pix"), pix))
            payment += [
                (_("Bank"), bank.bank_id.name or bank.bank_name),
                (_("Agency"), bank.edlab_agency),
                (selection(bank, "edlab_account_kind") or _("Account"),
                 bank.acc_number),
            ]
            if pix and not bank.edlab_prefer_pix:
                payment.append((_("Pix"), pix))
        currency = me.edlab_beneficiary_currency_id
        if currency and currency != company.currency_id:
            payment.append((_("Currency"), currency.name))
        window = company._edlab_envelope_window()
        return {
            "address_lines": self._edlab_address_lines(),
            "window": window,
            "identification": [(k, v) for k, v in identification if v],
            "payment": [(k, v) for k, v in payment if v],
            "footer": company._edlab_statement_footer(),
            # The letterhead: the same company as the footer and the
            # figures. The template's res_company came out as the user's
            # other company in the browser route (one company's letterhead
            # on another's statement).
            "company": company,
            "caption": _(
                "Envelope proof: window %(top)s mm from the top and %(left)s mm "
                "from the left of the sheet, %(width)s x %(height)s mm. Fold on "
                "the dotted lines, top panel outward.",
                top=company.edlab_envelope_window_top, left=window["left"],
                width=window["width"], height=window["height"]),
        }

    def _edlab_statement_pdf(self, date_to=None, for_email=False):
        """The statement of this beneficiary as PDF bytes, plus the dict it
        was built from. ``for_email`` drops the envelope-window address
        block; the printed version keeps it. Rendered for real even under
        the test runner: a print batch merges PDFs, not HTML."""
        self.ensure_one()
        report_ref = "liber_copyright_contracts_reports.action_report_royalty_statement"
        report = self.env.ref(report_ref).with_context(force_report_rendering=True)
        date_to = date_to or fields.Date.context_today(self)
        statement = self.with_context(
            lang=self.lang or self.env.lang or "pt_BR")._edlab_royalty_statement_print(date_to=date_to)
        pdf_content, _dummy = report.sudo()._render_qweb_pdf(
            report_ref, res_ids=self.ids,
            data={"date_to": fields.Date.to_string(date_to), "no_window": for_email})
        return statement, pdf_content

    def _edlab_statement_attachment(self, date_to=None, for_email=True):
        """The statement as an attachment on the contact, plus the statement
        dict. Used by the e-mail wizard and by the author missions: one
        place renders, two places send."""
        self.ensure_one()
        date_to = date_to or fields.Date.context_today(self)
        statement, pdf_content = self._edlab_statement_pdf(date_to, for_email=for_email)
        # sudo: the contracts people who send statements need not hold
        # write on the contact.
        attachment = self.env["ir.attachment"].sudo().create({
            "name": _("Royalty statement - %s - %s.pdf") % (
                self.name, fields.Date.to_string(date_to)),
            "type": "binary",
            "datas": base64.b64encode(pdf_content),
            "res_model": "res.partner",
            "res_id": self.id,
            "mimetype": "application/pdf",
        })
        return statement, attachment
