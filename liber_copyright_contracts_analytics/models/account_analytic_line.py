# -*- coding: utf-8 -*-
import logging

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    edlab_royalty_percentage = fields.Float(
        string="Royalty %",
        digits=(5, 2),
        help="Royalty percentage applied, taken from the tier of the cumulative "
        "quantity of the work sold up to this invoice.",
    )
    edlab_source_move_line_id = fields.Many2one(
        "account.move.line",
        string="Source Invoice Line",
        index=True,
        ondelete="cascade",
        help="Invoice line this royalty analytic line was generated from. "
        "Used to avoid booking the same royalty twice.",
    )
    edlab_payment_cutoff_line_id = fields.Many2one(
        "edlab.contract.royalty.line",
        string="Payment Cutoff Of",
        index=True,
        ondelete="cascade",
        help="Set on the compensating entry that settles the royalty debt "
        "accrued up to the beneficiary's last payment date. Stands in for the "
        "bill that will settle it once the payment module exists.",
    )
    edlab_advance_line_id = fields.Many2one(
        "edlab.contract.royalty.line",
        string="Recoupable Advance Of",
        index=True,
        ondelete="cascade",
        help="Set on the opening entry that books this royalty line's "
        "recoupable advance (already paid to the beneficiary) as a positive "
        "amount, recouped as royalties accrue.",
    )

    # The native Financial Account mirrors the source journal item (move_line_id).
    # Royalty analytic lines have no journal item, so for them fall back to the
    # account configured in the company's copyright settings; every other line
    # keeps the standard behaviour (mirror the journal item, else empty).
    general_account_id = fields.Many2one(
        related=False,
        compute="_compute_general_account_id",
        store=True,
        readonly=True,
    )

    edlab_amount_charged = fields.Monetary(
        string="Royalty Charged",
        compute="_compute_edlab_split_amounts",
        store=True,
        currency_field="currency_id",
        help="Negative side of the amount: royalty accrued/owed.",
    )
    edlab_amount_paid = fields.Monetary(
        string="Royalty Paid",
        compute="_compute_edlab_split_amounts",
        store=True,
        currency_field="currency_id",
        help="Positive side of the amount: payments/settlements.",
    )

    edlab_is_special_sale = fields.Boolean(
        string="Special Sale",
        readonly=True,
        copy=False,
        help="Booked as a special sale: the contract's highest percentage on "
        "the net invoiced amount.",
    )

    @api.depends("amount")
    def _compute_edlab_split_amounts(self):
        for line in self:
            line.edlab_amount_charged = line.amount if line.amount < 0 else 0.0
            line.edlab_amount_paid = line.amount if line.amount > 0 else 0.0

    @api.depends(
        "move_line_id.account_id",
        "edlab_source_move_line_id",
        "edlab_payment_cutoff_line_id",
        "date",
        "company_id.contract_royalty_general_account_id",
        "company_id.contract_royalty_liability_account_id",
        "company_id.contract_royalty_liability_months",
    )
    def _compute_general_account_id(self):
        today = fields.Date.today()
        for line in self:
            if line.move_line_id.account_id:
                line.general_account_id = line.move_line_id.account_id
            elif line.edlab_source_move_line_id or line.edlab_payment_cutoff_line_id:
                line.general_account_id = line._royalty_financial_account(today)
            else:
                line.general_account_id = False

    def _royalty_financial_account(self, today=None):
        """Expense account normally; the liability account once the royalty is
        overdue by more than the company's configured number of months."""
        self.ensure_one()
        today = today or fields.Date.today()
        company = self.company_id
        expense = company.contract_royalty_general_account_id
        liability = company.contract_royalty_liability_account_id
        months_limit = company.contract_royalty_liability_months
        if liability and months_limit and self.date:
            delta = relativedelta(today, self.date)
            months_overdue = delta.years * 12 + delta.months
            if months_overdue > months_limit:
                return liability
        return expense

    @api.model
    def _cron_reclassify_royalty_accounts(self):
        """Daily: move royalty lines that crossed the liability threshold from
        the expense account to the liability account (and vice-versa)."""
        lines = self.search(
            [
                "|",
                ("edlab_source_move_line_id", "!=", False),
                ("edlab_payment_cutoff_line_id", "!=", False),
            ]
        )
        lines._compute_general_account_id()
        # v19: recordset.flush() is gone; flush_recordset() is its replacement.
        lines.flush_recordset(["general_account_id"])

    @api.model
    def _edlab_backfill_plan_columns(self):
        """Mirror each royalty line's account into its PLAN column (x_planN_id).

        The royalty engine used to write only ``account_id`` -- the Project
        plan's column -- while the copyright accounts live in their own plan.
        Everything core aggregates per plan (the account form's balance/"Gross
        Margin", the plan reports) reads the plan column and therefore saw ZERO
        over hundreds of entries. The engine now writes both columns; this
        backfills the lines booked before it did. Idempotent; returns how many
        lines were completed. Called by the 19.0.1.3.0 migration.
        """
        lines = self.sudo().search([
            ("account_id", "!=", False),
            "|", "|", "|",
            ("edlab_source_move_line_id", "!=", False),
            ("edlab_payment_cutoff_line_id", "!=", False),
            ("edlab_advance_line_id", "!=", False),
            # Manual entries on a copyright account are just as invisible to
            # the plan aggregation as the booked ones -- carry them along.
            ("account_id.is_copyright_analytic", "=", True),
        ])
        moved = 0
        for account, todo in lines.grouped("account_id").items():
            column = account.plan_id._column_name()
            if column == "account_id":
                continue
            missing = todo.filtered(lambda line: not line[column])
            if missing:
                missing.write({column: account.id})
                moved += len(missing)
        return moved

    @api.model
    def _edlab_purge_remessa_accruals(self):
        """Delete royalty accruals booked from remessa notes.

        Until 19.0.1.8.0 the engine took remessa notes (consignment, bonus,
        fair shipment -- auto-paid out_invoices) for sales. This removes what
        they booked. An entry already covered by the beneficiary's payment
        cutoff is NOT deleted: the cutoff settled it, so removing it alone
        would leave the account owing the author money back. Those are kept
        and returned for a human to look at (none in prod on 17/11/2026).

        Returns ``(removed, kept)``: a count and the kept recordset.
        """
        if "is_remessa" not in self.env["account.journal"]._fields:
            # Say it: a silent 0 here once passed for "nothing to purge" in
            # prod while 140 entries sat there (registry not fully loaded).
            _logger.warning(
                "Royalties: no remessa journal in the registry (is "
                "liber_nfe_remessa loaded?); remessa accruals NOT purged.")
            return 0, self.browse()
        lines = self.sudo().search([
            ("edlab_source_move_line_id.move_id.journal_id.is_remessa", "=", True),
        ])
        if not lines:
            return 0, self.browse()
        royalties = self.env["edlab.contract.royalty.line"].sudo().search([
            ("analytic_account_id", "in", lines.account_id.ids),
        ])
        cutoff_by_account = {}
        for royalty in royalties:
            cutoff_by_account[royalty.analytic_account_id.id] = royalty.last_payment_date
        kept = lines.filtered(
            lambda l: cutoff_by_account.get(l.account_id.id)
            and l.date <= cutoff_by_account[l.account_id.id])
        to_remove = lines - kept
        removed = len(to_remove)
        accounts = to_remove.account_id  # read before the lines are gone
        to_remove.unlink()
        # The intercompany layer keeps a draft accumulator of cross-company
        # accruals; it is a full recompute, so re-run it on what changed.
        touched = royalties.filtered(
            lambda r: r.analytic_account_id in accounts)
        if touched and hasattr(touched, "_edlab_sync_interco_charge"):
            touched._edlab_sync_interco_charge()
        return removed, kept
