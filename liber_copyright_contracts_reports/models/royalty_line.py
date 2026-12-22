# -*- coding: utf-8 -*-
from odoo import fields, models


class EdlabContractRoyaltyLine(models.Model):
    _inherit = "edlab.contract.royalty.line"

    edlab_currency_id = fields.Many2one(
        related="contract_id.currency_id",
        string="Royalty Currency",
    )
    # The advance as the beneficiary received it, when it was paid in their
    # currency: say EUR 800,00, which cost R$ 2.000,00 back then.
    # Converted at today's rate the reais read EUR 326 and the agent thinks
    # the advance was smaller; the statement in that currency shows and
    # recovers this amount instead.
    edlab_advance_paid_currency_id = fields.Many2one(
        "res.currency",
        string="Advance Paid In",
        help="Currency the recoupable advance was paid in, when it was not "
        "the company's.",
    )
    edlab_advance_paid_amount = fields.Monetary(
        string="Advance Paid (Currency)",
        currency_field="edlab_advance_paid_currency_id",
        help="What the beneficiary received for the recoupable advance, in "
        "the currency it was paid in (e.g. EUR 800,00 for R$ 2.000,00). A "
        "statement in that currency shows and recovers this amount, instead "
        "of converting the reais at the rate of the day.",
    )
    edlab_open_balance = fields.Monetary(
        string="Open Royalties",
        compute="_compute_edlab_open_balance",
        currency_field="edlab_currency_id",
        help="Royalties still owed on this line.",
    )

    def _compute_edlab_open_balance(self):
        for line in self:
            line.edlab_open_balance = (
                line._edlab_open_balance() if isinstance(line.id, int) else 0.0
            )

    def _edlab_advance_left_to_recoup(self, date_to):
        """Recoupable advance still to be recovered on this line at
        ``date_to`` (never negative).

        The advance is booked at the contract signature, so it usually sits
        BEFORE the last payment date. The cutoff entry settles it only when
        the accruals up to that date covered it; when they did not (an old
        contract that sold little, e.g. a migrated one whose last payment is
        31/12/2014), no settlement is booked and the leftover is still owed
        back. Filtering the advance by date (``date > cutoff``) dropped it in
        exactly that case, and the statement promised what the bill would not
        pay. So read what the account says instead: advance, accruals settled
        by the cutoff and the cutoff entry itself, up to ``date_to``.
        """
        self.ensure_one()
        account = self.analytic_account_id
        if not account:
            return 0.0
        AnalyticLine = self.env["account.analytic.line"].sudo()
        entries = AnalyticLine.search([
            ("account_id", "=", account.id),
            ("edlab_advance_line_id", "=", self.id),
            ("date", "<=", date_to),
        ])
        cutoff = self.last_payment_date
        if cutoff and cutoff <= date_to:
            entries |= AnalyticLine.search(
                self._edlab_accrual_entry_domain() + [("date", "<=", cutoff)])
            entries |= AnalyticLine.search([
                ("account_id", "=", account.id),
                ("edlab_payment_cutoff_line_id", "=", self.id),
            ])
        return max(sum(entries.mapped("amount")), 0.0)
