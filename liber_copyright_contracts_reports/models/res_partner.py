# -*- coding: utf-8 -*-
import re

import babel.core
import babel.dates

from odoo import _, api, fields, models


def edlab_book_type(product):
    """pbook, ebook or abook, as the statement declares in front of each work.

    The edition's ONIX product form (Metabooks) decides: AA is audio, E* is
    digital, B* is print. Half of the catalogue has no form yet, so the
    product name speaks next ("(audiolivro)", "e-book", "epub"). When neither
    says anything, nothing is declared -- a wrong label on a royalty
    statement is worse than none.
    """
    if not product:
        return ""
    form = (product.metabooks_product_form or "") if "metabooks_product_form" in product._fields else ""
    name = product.name or ""
    if form == "AA" or re.search(r"audiolivro|audiobook", name, re.I):
        return "abook"
    if form.startswith("E") or re.search(r"e-?book|epub", name, re.I):
        return "ebook"
    if form.startswith("B"):
        return "pbook"
    return ""


def edlab_work_label(product):
    """The work as the statement prints it: "pbook \N{EM DASH} Title"."""
    kind = edlab_book_type(product)
    title = product.display_name or ""
    return "%s \N{EM DASH} %s" % (kind, title) if kind else title


class ResPartner(models.Model):
    _inherit = "res.partner"

    edlab_royalty_line_ids = fields.One2many(
        "edlab.contract.royalty.line",
        "partner_id",
        string="Royalty Lines",
        help="Royalty lines (across all contracts) where this contact is the "
        "beneficiary.",
    )
    is_edlab_author = fields.Boolean(
        string="Is Beneficiary",
        compute="_compute_is_edlab_author",
        store=True,
        help="True when this contact is the beneficiary of at least one "
        "royalty line.",
    )
    edlab_birthdate = fields.Date(string="Birth Date")
    edlab_rg = fields.Char(string="RG")
    edlab_pis = fields.Char(string="PIS")
    edlab_nationality = fields.Char(string="Nationality")
    edlab_birth_place = fields.Char(
        string="Place of Birth",
        help="City, state and country, as on the identity document.")
    # Sensitive personal data (LGPD): asked by funding programmes and public
    # calls that pay royalties, kept behind the contracts manager group. The
    # beneficiary declares them; nobody infers them.
    MARITAL_STATUS = [
        ("single", "Single"),
        ("married", "Married"),
        ("stable_union", "Stable union"),
        ("divorced", "Divorced"),
        ("separated", "Separated"),
        ("widowed", "Widowed"),
    ]
    edlab_marital_status = fields.Selection(
        MARITAL_STATUS, string="Marital Status",
        groups="liber_copyright_contracts.group_contract_manager")
    EDUCATION = [
        ("none", "No schooling"),
        ("elementary", "Elementary"),
        ("secondary", "Secondary"),
        ("higher", "Higher education"),
        ("postgraduate", "Postgraduate"),
    ]
    edlab_education = fields.Selection(
        EDUCATION, string="Education",
        groups="liber_copyright_contracts.group_contract_manager")
    # The five IBGE categories plus the right not to answer.
    RACE = [
        ("white", "White (branca)"),
        ("black", "Black (preta)"),
        ("brown", "Brown (parda)"),
        ("yellow", "Yellow (amarela)"),
        ("indigenous", "Indigenous"),
        ("not_declared", "Prefers not to declare"),
    ]
    edlab_race = fields.Selection(
        RACE, string="Self-declared Race/Color",
        groups="liber_copyright_contracts.group_contract_manager",
        help="Self-declaration, in the IBGE categories. Asked by public "
        "funding programmes; never filled in on the person's behalf.")
    # Companies: what the statement prints instead of CPF/RG.
    edlab_municipal_registration = fields.Char(
        string="Municipal Registration",
        help="Inscrição Municipal, for companies.")
    edlab_trade_name = fields.Char(
        string="Trade Name",
        help="Nome fantasia, when it differs from the legal name.")
    edlab_legal_representative_id = fields.Many2one(
        "res.partner", string="Collaborator",
        domain="[('is_company', '=', False)]",
        help="The person at the company who handles the contract and signs "
        "for it (nome do colaborador).")
    edlab_beneficiary_currency_id = fields.Many2one(
        "res.currency", string="Beneficiary Currency",
        default=lambda self: self.env.company.currency_id,
        help="Currency the beneficiary is paid in. Royalties are computed in "
        "the company currency; a foreign beneficiary's statement will "
        "convert to this one.")
    edlab_irrf_percentage = fields.Float(
        string="IRRF (%)",
        digits=(5, 2),
        help="Withholding income tax percentage deducted from the royalty "
        "statement total. Leave 0 when no withholding applies.",
    )
    edlab_last_statement_date = fields.Date(
        string="Last Statement Sent",
        readonly=True,
        copy=False,
        help="End date of the period covered by the last royalty statement "
        "emailed to this author.",
    )
    edlab_currency_id = fields.Many2one(
        "res.currency",
        compute="_compute_edlab_royalty_balance",
        string="Royalty Currency",
    )
    edlab_royalty_balance = fields.Monetary(
        string="Open Royalties",
        compute="_compute_edlab_royalty_balance",
        currency_field="edlab_currency_id",
        help="Royalties still owed to this author, all contracts combined.",
    )

    @api.depends("edlab_royalty_line_ids")
    def _compute_is_edlab_author(self):
        for partner in self:
            partner.is_edlab_author = bool(partner.edlab_royalty_line_ids)

    def _compute_edlab_royalty_balance(self):
        for partner in self:
            partner.edlab_currency_id = self.env.company.currency_id
            partner.edlab_royalty_balance = sum(
                line._edlab_open_balance()
                for line in partner.edlab_royalty_line_ids
                if isinstance(line.id, int)
            )

    def action_open_royalty_statement_wizard(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Royalty Statement"),
            "res_model": "edlab.royalty.statement.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_partner_ids": [(6, 0, self.ids)]},
        }

    # ------------------------------------------------------------------
    # Statement data (used by the QWeb report and the sending wizard)
    # ------------------------------------------------------------------
    def _edlab_statement_date_label(self, value):
        """'15 de setembro de 2025' in pt-BR, 'September 15, 2025' in
        English: the long date of the language the statement is rendered
        in (the beneficiary's, see the report parser)."""
        lang = (self.env.context.get("lang") or "pt_BR").replace("-", "_")
        try:
            return babel.dates.format_date(value, format="long", locale=lang)
        except (babel.core.UnknownLocaleError, ValueError):
            return babel.dates.format_date(value, format="long", locale="pt_BR")

    def _edlab_open_payment_bills(self):
        """The author's open royalty payment bills (one row per bill).

        A bill is open when it is an uncancelled vendor bill (``in_invoice``)
        still owing money (``not_paid``/``partial``/``in_payment``) and at least
        one of its lines pays a royalty line belonging to this author. Its
        residual is what the author is still owed through that bill, so it should
        match the statement total."""
        self.ensure_one()
        line_ids = self.edlab_royalty_line_ids.ids
        if not line_ids:
            return []
        bill_lines = self.env["account.move.line"].sudo().search(
            [
                ("edlab_royalty_line_id", "in", line_ids),
                ("move_id.move_type", "=", "in_invoice"),
                ("move_id.state", "!=", "cancel"),
                ("move_id.payment_state", "in", ("not_paid", "partial", "in_payment")),
            ]
        )
        state_labels = {
            "not_paid": _("open"),
            "partial": _("partially paid"),
            "in_payment": _("in payment"),
        }
        bills = []
        for move in bill_lines.mapped("move_id").sorted(
            key=lambda m: (m.invoice_date or m.date, m.name or "")
        ):
            # The bills listed here are the OPEN ones, so the payment date the
            # author cares about is the one they will be paid ON: the due date.
            # A bill already settled never reaches this list at all.
            due = move.invoice_date_due
            bills.append(
                {
                    "name": move.name,
                    "date": move.invoice_date or move.date,
                    "date_label": self._edlab_statement_date_label(
                        move.invoice_date or move.date
                    ),
                    "due_date": due,
                    "due_label": self._edlab_statement_date_label(due) if due else "",
                    "amount_total": move.amount_total,
                    "amount_residual": move.amount_residual,
                    "state_label": state_labels.get(
                        move.payment_state, move.payment_state or ""
                    ),
                }
            )
        return bills

    def _edlab_special_sales_rows(self, date_from, date_to):
        """Detailed special sales of this beneficiary's works in the period.

        Read from the accruals the royalty engine booked AS special (see
        res.company._edlab_is_special_sale), so the rows are exactly the
        sales paid at the contract's highest percentage on the net -- an
        invoice or a counter sale, of whatever company of the group sold it.
        One row per sale line: customer, document, work, copies, discount
        against the cover price and net amount. ``date_from`` is optional
        (None => from the beginning)."""
        self.ensure_one()
        royalties = (
            self.env["edlab.contract.royalty.line"]
            .sudo()
            .search([("partner_id", "=", self.id)])
        )
        if not royalties:
            return []
        domain = [
            ("account_id", "in", royalties.analytic_account_id.ids),
            ("edlab_is_special_sale", "=", True),
        ]
        if date_from:
            domain.append(("date", ">=", date_from))
        if date_to:
            domain.append(("date", "<=", date_to))
        accruals = self.env["account.analytic.line"].sudo().search(
            domain, order="date, id"
        )
        rows = []
        for accrual in accruals:
            line = accrual.edlab_source_move_line_id
            pos_line = (
                accrual.edlab_source_pos_line_id
                if "edlab_source_pos_line_id" in accrual._fields
                else False
            )
            if line:
                customer, ref = line.move_id.partner_id, line.move_id.name
                product, qty, net = line.product_id, line.quantity, line.price_subtotal
                discount = line.discount
            elif pos_line:
                customer, ref = pos_line.order_id.partner_id, pos_line.order_id.name
                product, qty, net = pos_line.product_id, pos_line.qty, pos_line.price_subtotal
                discount = pos_line.discount
            else:
                continue
            off = accrual.company_id._edlab_cover_discount({
                "product": product, "quantity": qty,
                "price_subtotal": net, "discount": discount,
            })
            rows.append(
                {
                    "customer": customer.display_name or "",
                    "invoice": ref,
                    "work": edlab_work_label(product),
                    "qty": int(qty) if qty == int(qty) else qty,
                    "discount_label": ("%.2f" % off).replace(".", ",") + "%",
                    "amount": net,
                }
            )
        return rows

    def _edlab_royalty_statement(self, date_to=None):
        """Aggregate this author's royalties still open, tied to the bill.

        ``date_to`` is the end of the covered period (defaults to today). The
        statement covers, per royalty line, everything accrued **since that
        line's last payment** (or from the very beginning when it was never
        paid) up to ``date_to``. The last payment date
        settles every accrual up to it (via the analytic cutoff entry), so the
        remaining accruals are exactly the open balance -- which is exactly what
        an open payment bill contains. The statement total therefore equals
        ``_edlab_open_balance()`` and matches the bill(s) reported below.

        One row per royalty line (work/channel) with an open balance, across all
        the author's contracts: copies sold, base amount, royalty percentage (or
        "variable" when tiers changed) and the royalty owed.
        """
        self.ensure_one()
        AnalyticLine = self.env["account.analytic.line"].sudo()
        currency = self.env.company.currency_id
        today = fields.Date.context_today(self)
        date_to = date_to or today
        rows = []
        total = 0.0
        recouped = 0.0
        # Earliest last-payment date across the lines that carry an open balance,
        # used to label the period. Stays None (=> "since the beginning") as soon
        # as one such line was never paid, since its numbers go back to the start.
        period_start = None
        period_from_beginning = False
        for line in self.edlab_royalty_line_ids.sorted(
            key=lambda l: (l.contract_id.name or "", l.product_id.display_name or "")
        ):
            account = line.analytic_account_id
            if not account:
                continue
            cutoff = line.last_payment_date
            # Accrual entries (extension hook: includes e.g. audit residuals)
            domain = line._edlab_accrual_entry_domain()
            # Only accruals dated after the last payment remain open; without a
            # payment, everything from the start is open. Bounded above by the
            # period end (with date_to = today, the sum equals the analytic open
            # balance and hence the bill).
            if cutoff:
                domain.append(("date", ">", cutoff))
            domain.append(("date", "<=", date_to))
            entries = AnalyticLine.search(domain)
            if not entries:
                continue
            if cutoff:
                if period_start is None or cutoff < period_start:
                    period_start = cutoff
            else:
                period_from_beginning = True
            qty = sum(entries.mapped("unit_amount"))
            amount = -sum(entries.mapped("amount"))
            base = sum(
                -entry.amount * 100.0 / entry.edlab_royalty_percentage
                for entry in entries
                if entry.edlab_royalty_percentage
            )
            percentages = sorted(set(entries.mapped("edlab_royalty_percentage")))
            if len(percentages) == 1:
                pct_label = ("%.2f" % percentages[0]).replace(".", ",") + "%"
            else:
                pct_label = _("variable")
            rows.append(
                {
                    "line": line,
                    "work": edlab_work_label(line.product_id),
                    "contract": line.contract_id.name,
                    "qty": int(qty) if qty == int(qty) else qty,
                    "base": currency.round(base),
                    "percentage_label": pct_label,
                    "amount": currency.round(amount),
                }
            )
            total += amount
            # The recoupable advance is money ALREADY PAID to the author, and it
            # is recovered as the royalties accrue: the bill deducts it (it lives
            # on the analytic account, so _edlab_open_balance nets it out). The
            # statement was summing accruals only, so it promised the author more
            # than the bill would pay -- the two numbers have to be the same one.
            # Each line recovers its own advance from its own royalties, never
            # more than they earned (the leftover waits for future sales).
            left = line._edlab_advance_left_to_recoup(date_to)
            row_recouped = min(left, max(amount, 0.0))
            rows[-1].update({
                "advance_left": currency.round(left),
                "advance_recouped": currency.round(row_recouped),
                # The share of the advance still open, the same in any
                # currency: what lets an advance paid in foreign currency be
                # recovered in that currency.
                "advance_left_ratio": (
                    left / line.recoupable_advance if line.recoupable_advance else 0.0),
            })
            recouped += row_recouped
        accrued = currency.round(total)
        # Cannot recover more than what was earned: the leftover stays to be
        # recouped against future royalties.
        recouped = currency.round(min(recouped, accrued))
        total = currency.round(accrued - recouped)
        irrf_pct = self.edlab_irrf_percentage or 0.0
        irrf = currency.round(total * irrf_pct / 100.0)
        bank = self.bank_ids[:1]
        address = ", ".join(
            part.strip()
            for part in (self.contact_address or "").split("\n")
            if part.strip()
        )
        # Period label: from the last payment (or the beginning) up to date_to.
        date_from = None if period_from_beginning else period_start
        today_label = self._edlab_statement_date_label(today)
        date_to_label = self._edlab_statement_date_label(date_to)
        if date_from:
            period_label = "%s\N{EN DASH}%s" % (
                self._edlab_statement_date_label(date_from),
                date_to_label,
            )
        else:
            period_label = _("since the beginning \N{EN DASH}%s") % date_to_label
        bills = self._edlab_open_payment_bills()
        special_sales = self._edlab_special_sales_rows(date_from, date_to)
        special_sales_total = currency.round(
            sum(row["amount"] for row in special_sales)
        )
        works = list(dict.fromkeys(row["work"] for row in rows))
        # Advances paid to the beneficiary (per work), declared when any exists.
        advance_lines = self.edlab_royalty_line_ids.filtered(
            lambda l: l.recoupable_advance or l.non_recoupable_advance
        ).sorted(
            key=lambda l: (l.contract_id.name or "", l.product_id.display_name or "")
        )
        advances = [
            {
                "line": line,
                "work": edlab_work_label(line.product_id),
                "contract": line.contract_id.name,
                "recoupable": currency.round(line.recoupable_advance),
                "non_recoupable": currency.round(line.non_recoupable_advance),
            }
            for line in advance_lines
        ]
        recoupable_advance_total = currency.round(
            sum(a["recoupable"] for a in advances)
        )
        non_recoupable_advance_total = currency.round(
            sum(a["non_recoupable"] for a in advances)
        )
        return {
            "partner": self,
            "date_from": date_from,
            "date_to": date_to,
            "period_label": period_label,
            "today_label": today_label,
            "bills": bills,
            "special_sales": special_sales,
            "special_sales_total": special_sales_total,
            "advances": advances,
            "recoupable_advance_total": recoupable_advance_total,
            "non_recoupable_advance_total": non_recoupable_advance_total,
            "works": works,
            "works_label": ", ".join(works),
            "address": address,
            "bank": bank,
            "rows": rows,
            # `accrued` is what the works earned; `total` is what is actually
            # payable (accrued minus the advance recovered in this period), and
            # it is the number the bill is built from. Keeping both apart is what
            # lets the statement show the author WHY the two differ.
            "accrued": accrued,
            "advance_recouped": recouped,
            "advance_balance": currency.round(sum(
                r["advance_left"] - r["advance_recouped"] for r in rows)),
            "total": total,
            "irrf_pct": irrf_pct,
            "irrf": irrf,
            "net": currency.round(total - irrf),
            "currency": currency,
        }
