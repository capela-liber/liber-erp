# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    # Was related="edlab_source_move_line_id.company_id": right for invoices,
    # blind to the counter. Same column, now fed by whichever source the
    # accrual came from.
    edlab_source_company_id = fields.Many2one(
        related=False,
        compute="_compute_edlab_source_company_id",
        store=True,
        readonly=True,
    )

    @api.depends(
        "edlab_source_move_line_id.company_id",
        "edlab_source_pos_line_id.order_id.company_id",
    )
    def _compute_edlab_source_company_id(self):
        for line in self:
            line.edlab_source_company_id = (
                line.edlab_source_move_line_id.company_id
                or line.edlab_source_pos_line_id.order_id.company_id
            )
