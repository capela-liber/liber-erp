# -*- coding: utf-8 -*-
from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _create_payments(self):
        """Paying through the "Paid with royalties" journal is what makes the
        sale an author purchase: stamp the invoices, so the contract's
        consult button and the "Author purchases" filter find them. Who may
        pay that way is checked by account.payment.action_post (a
        beneficiary of a contract in force)."""
        payments = super()._create_payments()
        for wizard in self:
            if wizard.company_id._edlab_is_purchase_journal(wizard.journal_id):
                wizard.line_ids.move_id.filtered(
                    lambda m: m.move_type == "out_invoice"
                ).sudo().write({"edlab_author_purchase": True})
        return payments
