# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.tools import float_round


class EdlabContract(models.Model):
    _inherit = "edlab.contract"

    edlab_purchase_count = fields.Integer(
        string="Author Purchases",
        compute="_compute_edlab_purchase_count",
    )

    def _edlab_purchase_domain(self):
        """The beneficiaries' author purchases: invoices the commercial team
        marked as such, in the contract's company."""
        self.ensure_one()
        return [
            ("move_type", "=", "out_invoice"),
            ("edlab_author_purchase", "=", True),
            ("partner_id.commercial_partner_id", "in",
             self.partner_ids.commercial_partner_id.ids),
            ("company_id", "=", self.company_id.id),
        ]

    @api.depends("partner_ids")
    def _compute_edlab_purchase_count(self):
        Move = self.env["account.move"].sudo()
        for contract in self:
            contract.edlab_purchase_count = (
                Move.search_count(contract._edlab_purchase_domain())
                if isinstance(contract.id, int) and contract.partner_ids else 0)

    def action_view_author_purchases(self):
        """Consult only: the purchases are born on the commercial team's
        invoices ("Author purchase" box), not at the contract -- the contract
        belongs to the legal department."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Author purchases - %s", self.name),
            "res_model": "account.move",
            "domain": self._edlab_purchase_domain(),
            "views": [
                (self.env.ref("account.view_out_invoice_tree").id, "list"),
                (self.env.ref("account.view_move_form").id, "form"),
            ],
            "context": {"create": False},
        }

    # ------------------------------------------------------------------
    # The offset on the author's bill
    # ------------------------------------------------------------------
    def _prepare_royalty_bill_vals(self, partner, items, company):
        """Deduct the books the author bought, AFTER the IRRF.

        The IRRF layer (our super) already withheld the tax on the gross
        royalties -- that is the right base: the books are paid WITH
        royalties, they do not make them smaller. What is left is the net
        the author would receive; the purchases come off it, up to it and
        never beyond, so the bill is never negative and the remainder waits
        for the next bill."""
        vals = super()._prepare_royalty_bill_vals(partner, items, company)
        account = company.contract_purchase_account_id
        if not account:
            return vals
        pending = partner._edlab_purchase_pending(company)
        if float_round(pending, precision_digits=2) <= 0:
            return vals
        net = sum(
            cmd[2].get("quantity", 1.0) * cmd[2].get("price_unit", 0.0)
            for cmd in vals["invoice_line_ids"] if cmd[0] == 0)
        offset = float_round(min(pending, net), precision_digits=2)
        if offset <= 0:
            return vals
        vals["invoice_line_ids"].append((0, 0, {
            "name": _("Books bought, paid with royalties - %s", partner.name),
            "quantity": 1.0,
            "price_unit": -offset,
            "account_id": account.id,
            "tax_ids": [(6, 0, [])],
            "edlab_purchase_offset": True,
        }))
        return vals
