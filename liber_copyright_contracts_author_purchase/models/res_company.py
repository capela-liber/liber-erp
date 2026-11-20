# -*- coding: utf-8 -*-
from odoo import _, fields, models

PURCHASE_JOURNAL_CODE = "PDA"
PURCHASE_ACCOUNT_CODE = "1.1.9.99.01"


class ResCompany(models.Model):
    _inherit = "res.company"

    contract_author_pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Author Price List",
        help="Price list suggested on the sales orders of authors (the "
        "contract's Author Purchases button). The \"Authors\" list shipped "
        "with the module charges the buyer's own works at 50% off and the "
        "rest of the catalogue at 30% off.",
    )
    contract_purchase_journal_id = fields.Many2one(
        "account.journal",
        string="Paid with Royalties Journal",
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', id)]",
        help="Payment journal of the invoices an author pays with royalties. "
        "Only a beneficiary of a contract in force may pay with it; the "
        "amount waits on the offset account until the author's bill deducts "
        "it.",
    )
    contract_purchase_account_id = fields.Many2one(
        "account.account",
        string="Royalties Offset Account",
        domain="[('company_ids', 'in', id), ('reconcile', '=', True)]",
        help="Account where the author's book purchases wait to be offset "
        "against their royalties. Debited by the payment, credited by the "
        "author's bill. Must allow reconciliation.",
    )

    def _edlab_ensure_purchase_journal(self):
        """Create the offset account and the "Paid with royalties" journal
        when the company has a chart and none is set. Idempotent."""
        self.ensure_one()
        if self.contract_purchase_journal_id:
            return self.contract_purchase_journal_id
        Account = self.env["account.account"].sudo().with_company(self)
        if not Account.search_count([("company_ids", "in", self.id)], limit=1):
            return self.env["account.journal"]  # no chart yet
        account = self.contract_purchase_account_id
        if not account:
            account = Account.search([
                ("code", "=", PURCHASE_ACCOUNT_CODE),
                ("company_ids", "in", self.id)], limit=1) or Account.create({
                    "name": _("Royalties to offset (author purchases)"),
                    "code": PURCHASE_ACCOUNT_CODE,
                    "account_type": "asset_current",
                    "reconcile": True,
                    "company_ids": [(6, 0, self.ids)],
                })
            self.contract_purchase_account_id = account
        Journal = self.env["account.journal"].sudo().with_company(self)
        journal = Journal.search([
            ("code", "=", PURCHASE_JOURNAL_CODE),
            ("company_id", "=", self.id)], limit=1)
        if not journal:
            journal = Journal.create({
                "name": _("Paid with royalties"),
                "code": PURCHASE_JOURNAL_CODE,
                "type": "bank",
                "company_id": self.id,
                "default_account_id": account.id,
            })
        # Names are written in the installer's language (English on a
        # command-line install); the house reads Portuguese.
        if self.env["res.lang"]._lang_get("pt_BR"):
            journal.with_context(lang="pt_BR").name = "Pago com direito autoral"
            account.with_context(lang="pt_BR").name = \
                "Direitos autorais a compensar (compras de autores)"
        # The money never leaves: the receipt lands on the offset account
        # itself, not on an "outstanding receipts" account waiting for a
        # bank statement that will never come.
        journal.inbound_payment_method_line_ids.write({"payment_account_id": account.id})
        self.contract_purchase_journal_id = journal
        return journal

    def _edlab_is_purchase_journal(self, journal):
        self.ensure_one()
        return bool(journal) and journal == self.contract_purchase_journal_id
