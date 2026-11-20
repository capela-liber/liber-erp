# -*- coding: utf-8 -*-
from odoo import _, models
from odoo.exceptions import UserError


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def action_post(self):
        """"Paid with royalties" is for authors in force only.

        Odoo cannot hide a journal per customer, so the rule lives where the
        payment becomes real. It is a customer RECEIPT (the house never pays
        out through it: the author is paid by their bill), from a beneficiary
        of a contract in force in the same company -- an expired or
        cancelled contract, or no contract at all, has no royalties to pay
        with."""
        for payment in self:
            company = payment.company_id
            if not company._edlab_is_purchase_journal(payment.journal_id):
                continue
            if payment.payment_type != "inbound" or payment.partner_type != "customer":
                raise UserError(_(
                    "The \"%s\" journal only receives customer payments: "
                    "authors are paid through their royalty bill.",
                    payment.journal_id.display_name))
            partner = payment.partner_id
            if not partner or not partner._edlab_royalty_lines_in_force(company=company):
                raise UserError(_(
                    "%(partner)s cannot pay with royalties: only a beneficiary "
                    "of a copyright contract in force at %(company)s can. "
                    "Check that the contract is valid (not expired or "
                    "cancelled) and that the customer is the beneficiary on "
                    "its royalty line.",
                    partner=partner.display_name or _("This customer"),
                    company=company.display_name))
        return super().action_post()
