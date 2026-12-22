# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.tools import float_round

IN_FORCE = ("valid", "renewed")


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _edlab_statement_money_keys(self):
        keys, lists, dicts = super()._edlab_statement_money_keys()
        return keys | {"book_purchases_pending", "book_purchases_offset",
                       "net_after_purchases", "book_purchases_carried", "pending"}, lists | {"book_purchases"}, dicts

    # ------------------------------------------------------------------
    # Who is an author "in force"
    # ------------------------------------------------------------------
    def _edlab_royalty_lines_in_force(self, company=None, day=None):
        """Royalty lines of this buyer (its commercial entity: the person,
        or the heir who took over the line) under a contract IN FORCE today.

        One rule, used twice: it is what the "own works" price rule reads
        and what the "Paid with royalties" journal checks. An expired or
        cancelled contract buys nothing; no contract buys nothing."""
        self.ensure_one()
        day = day or fields.Date.context_today(self)
        domain = [
            ("partner_id.commercial_partner_id", "=", self.commercial_partner_id.id),
            ("contract_id.state", "in", IN_FORCE),
        ]
        if company:
            domain.append(("contract_id.company_id", "=", company.id))
        lines = self.env["edlab.contract.royalty.line"].sudo().search(domain)
        return lines.filtered(lambda l: l.contract_id._edlab_in_term(day))

    # ------------------------------------------------------------------
    # Purchases waiting to be offset
    # ------------------------------------------------------------------
    def _edlab_purchase_offset_lines(self, company):
        """Open journal items of this author on the company's offset account
        (debit = purchase paid with royalties, not yet deducted)."""
        self.ensure_one()
        account = company.contract_purchase_account_id
        if not account:
            return self.env["account.move.line"]
        return self.env["account.move.line"].sudo().search([
            ("account_id", "=", account.id),
            ("partner_id", "=", self.commercial_partner_id.id),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("company_id", "=", company.id),
        ])

    def _edlab_purchase_pending(self, company):
        """Purchases still to be offset: open debit on the offset account,
        minus what draft author bills already set aside (so two bills
        generated before either is posted never deduct the same purchase)."""
        self.ensure_one()
        lines = self._edlab_purchase_offset_lines(company)
        open_amount = sum(lines.mapped("amount_residual"))
        drafts = self.env["account.move.line"].sudo().search([
            ("edlab_purchase_offset", "=", True),
            ("move_id.state", "=", "draft"),
            ("partner_id", "=", self.commercial_partner_id.id),
            ("company_id", "=", company.id),
        ])
        # A draft offset line is a credit (negative price on a bill line).
        reserved = -sum(drafts.mapped("price_subtotal"))
        return max(float_round(open_amount - reserved, precision_digits=2), 0.0)

    # ------------------------------------------------------------------
    # The statement
    # ------------------------------------------------------------------
    def _edlab_statement_net(self, res, currency):
        super()._edlab_statement_net(res, currency)
        if "book_purchases_pending" in res:
            pending = res["book_purchases_pending"]
            offset = currency.round(min(pending, max(res["net"], 0.0)))
            res.update({
                "book_purchases_offset": offset,
                "net_after_purchases": currency.round(res["net"] - offset),
                "book_purchases_carried": currency.round(pending - offset),
            })

    def _edlab_royalty_statement(self, date_to=None):
        """Declare the book purchases and what they take off the payable.

        IRRF is on the gross royalties (the purchase is paid WITH royalties,
        it does not reduce them), so it stays as the reports layer computed
        it; the purchases come off the net, never below zero -- the same
        arithmetic the author's bill follows."""
        res = super()._edlab_royalty_statement(date_to=date_to)
        currency = res["currency"]
        company = self.env.company
        rows = []
        for line in self._edlab_purchase_offset_lines(company).sorted("date"):
            invoices = line.payment_id.reconciled_invoice_ids
            rows.append({
                "date_label": line.date.strftime("%d/%m/%Y"),
                "invoice": ", ".join(invoices.mapped("name")) or line.move_id.name,
                "origin": ", ".join(o for o in invoices.mapped("invoice_origin") if o),
                "amount": currency.round(line.debit),
                "pending": currency.round(line.amount_residual),
            })
        pending = currency.round(sum(r["pending"] for r in rows))
        offset = currency.round(min(pending, max(res["net"], 0.0)))
        res.update({
            "book_purchases": rows,
            "book_purchases_pending": pending,
            "book_purchases_offset": offset,
            "net_after_purchases": currency.round(res["net"] - offset),
            # What the net could not cover: said in the summary, or the
            # reader sees R$ 490 of books and only R$ 7,94 coming off.
            "book_purchases_carried": currency.round(pending - offset),
        })
        return res
