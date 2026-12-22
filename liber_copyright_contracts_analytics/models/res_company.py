# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # v19: analytic groups were replaced by analytic plans (account.analytic.plan).
    contract_analytic_group_id = fields.Many2one(
        "account.analytic.plan",
        string="Analytic Plan",
        help="Analytic plan under which the analytic accounts created from "
        "copyright contracts are placed.",
    )
    def _contract_analytic_plan(self):
        """O plano onde vivem os analíticos de direitos autorais.

        Cai no plano que o módulo traz ("Copyright Contracts") quando a empresa
        não escolheu outro. É o ÚNICO ponto que decide isso: tanto a criação das
        contas quanto o filtro do menu passam por aqui, senão as duas respostas
        divergem e o menu mostra um conjunto que não é o que ele criou.
        """
        self.ensure_one()
        if self.contract_analytic_group_id:
            return self.contract_analytic_group_id
        return self.env.ref(
            "liber_copyright_contracts_analytics.analytic_plan_copyright",
            raise_if_not_found=False,
        ) or self.env["account.analytic.plan"]

    contract_royalty_general_account_id = fields.Many2one(
        "account.account",
        string="Royalty Expense Account",
        domain="[('company_ids', 'in', id)]",
        help="Expense account recorded on royalty analytic lines while they are "
        "still within the operational window (not yet overdue as a liability).",
    )
    contract_royalty_liability_account_id = fields.Many2one(
        "account.account",
        string="Liability Account",
        domain="[('company_ids', 'in', id)]",
        help="Liability account used on royalty analytic lines that are overdue "
        "beyond the threshold below (no longer an operational expense).",
    )
    contract_royalty_liability_months = fields.Integer(
        string="Liability After (months)",
        default=20,
        help="A royalty overdue by more than this many months is reclassified "
        "from the expense account to the liability account. 0 disables it.",
    )
    contract_special_sales_team_ids = fields.Many2many(
        "crm.team",
        string="Special Sales Channels",
        help="Sales from these channels are treated as special sales: their "
        "royalties are always computed on the net invoiced amount (the "
        "invoice), never on the sales/cover price, no matter the royalty "
        "line's 'On Sales Price' setting. Requires the minimum discount below.",
    )
    contract_special_min_discount = fields.Float(
        string="Special Sales Min. Discount (%)",
        digits=(5, 2),
        help="A sale is special when its discount, measured against the "
        "cover price (the product's sales price), is ABOVE this percentage. "
        "With channels listed and 0 here, every sale of those channels is "
        "special. Special sales pay the contract's highest percentage on the "
        "net invoiced amount.",
    )
    special_sales_count = fields.Integer(
        string="Special Sales",
        compute="_compute_special_sales_count",
    )

    def _edlab_cover_discount(self, item):
        """Discount of a sale item measured against the COVER price (the
        product's sales price), in %. The line's own discount field is not
        enough: a book sold at R$ 5 against a R$ 100 cover is often invoiced
        with price 5 and "0% discount" -- 95% off in fact. Falls back to the
        line discount when the product has no cover price."""
        cover = item["product"].lst_price
        if cover and item["quantity"]:
            return 100.0 * (1.0 - item["price_subtotal"] / (item["quantity"] * cover))
        return item["discount"] or 0.0

    def _edlab_is_special_sale(self, item):
        """Whether a sale item is a special sale under THIS (contract-holding)
        company's settings -- whatever company made the sale.

        - no channel and no minimum: the rule is off;
        - channels listed: only sales of those channels (empty = any channel);
        - minimum above 0: the cover discount must be strictly ABOVE it;
          with channels listed and minimum 0, every sale of those channels
          is special (the original behaviour)."""
        self.ensure_one()
        teams = self.contract_special_sales_team_ids
        minimum = self.contract_special_min_discount or 0.0
        if not teams and not minimum:
            return False
        if teams and item["team"] not in teams:
            return False
        if not minimum:
            return True
        return self._edlab_cover_discount(item) > minimum

    def _special_sales_domain(self):
        """Customer invoices with a sale the royalty engine booked as SPECIAL
        on this company's contracts. Read from the accruals themselves, so
        the screen and the money follow one rule -- and a sister company's
        sale (one company selling another's book) is listed too."""
        self.ensure_one()
        lines = self.env["account.analytic.line"].sudo().search([
            ("company_id", "=", self.id),
            ("edlab_is_special_sale", "=", True),
            ("edlab_source_move_line_id", "!=", False),
        ])
        moves = lines.edlab_source_move_line_id.move_id
        if not moves:
            return [("id", "=", False)]
        return [("id", "in", moves.ids)]

    @api.depends("contract_special_sales_team_ids", "contract_special_min_discount")
    def _compute_special_sales_count(self):
        Move = self.env["account.move"].sudo()
        for company in self:
            company.special_sales_count = Move.search_count(
                company._special_sales_domain()
            )

    def action_view_special_sales(self):
        """Open the customer invoices that qualify as special sales."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Special Sales"),
            "res_model": "account.move",
            "domain": self._special_sales_domain(),
            "view_mode": "list,form",
            "context": {"create": False, "default_move_type": "out_invoice"},
        }
