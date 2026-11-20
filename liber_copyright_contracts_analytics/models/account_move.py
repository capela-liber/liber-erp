# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    # The 'sale' module defines the same field; we only depend on the lighter
    # 'sales_team', so we add it here to tag an invoice's sales team. If 'sale'
    # is installed later, both definitions merge on the same name/comodel.
    team_id = fields.Many2one(
        "crm.team",
        string="Sales Channel",
        help="Sales channel of this invoice. Sales from the company's special "
        "sales channels (with a qualifying discount) have their royalties computed "
        "on the net invoiced amount.",
    )

    def _edlab_is_remessa_note(self):
        """True for a note booked in a remessa journal (consignment, bonus,
        fair shipment): stock moving with a fiscal note, never a sale.

        Such a note is an out_invoice that `liber_nfe_remessa` auto-settles on
        posting, so it is "posted and paid" exactly like a sale -- and it fed
        the royalty accrual until 17/11/2026 (140 entries, R$ 3.456,18 in prod,
        reported from the n-1 royalty statements). Royalties are owed on SALES;
        the sale of a consigned copy is the settlement invoice, the sale at a
        fair is the fair's own invoice (or PoS), and a bonus copy is a gift.

        Guarded by field existence: this module does not depend on
        `liber_nfe_remessa`; without it there is no remessa journal at all.
        """
        self.ensure_one()
        journal = self.journal_id
        return bool("is_remessa" in journal._fields and journal.is_remessa)

    def action_generate_royalty_analytic_lines(self):
        """Generate royalty analytic lines from the selected paid invoices."""
        moves = self.filtered(
            lambda m: m.move_type == "out_invoice"
            and m.state == "posted"
            and m.payment_state in ("paid", "in_payment", "reversed")
            and not m._edlab_is_remessa_note()
        )
        templates = moves.invoice_line_ids.product_id.product_tmpl_id
        royalty_lines = self.env["edlab.contract.royalty.line"].search(
            [
                ("product_id", "in", templates.ids),
                ("analytic_account_id", "!=", False),
            ]
        )
        return royalty_lines._book_royalties_from_invoices(moves)
