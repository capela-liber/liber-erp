# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    edlab_source_pos_line_id = fields.Many2one(
        "pos.order.line",
        string="Source PoS Line",
        index="btree_not_null",
        ondelete="cascade",
        readonly=True,
        copy=False,
        help="Point of Sale line (counter sale without invoice) this royalty "
        "accrued from.",
    )

    @api.depends("edlab_source_pos_line_id")
    def _compute_general_account_id(self):
        # A PoS accrual has no journal item, exactly like an invoice accrual:
        # it books to the royalty expense account, or to the liability one
        # once overdue. Core only knows the invoice source.
        super()._compute_general_account_id()
        today = fields.Date.today()
        for line in self:
            if (line.edlab_source_pos_line_id
                    and not line.move_line_id.account_id):
                line.general_account_id = line._royalty_financial_account(today)

    @api.model
    def _cron_reclassify_royalty_accounts(self):
        super()._cron_reclassify_royalty_accounts()
        lines = self.search([("edlab_source_pos_line_id", "!=", False)])
        lines._compute_general_account_id()
        lines.flush_recordset(["general_account_id"])
