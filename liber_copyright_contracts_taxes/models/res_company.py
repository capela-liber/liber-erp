# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    contract_tax_partner_id = fields.Many2one(
        "res.partner",
        string="Tax Authority",
        help="Government contact that receives the accumulated IRRF vendor "
        "bill. Withholding is only computed when this and the account below "
        "are set.",
    )
    contract_tax_account_id = fields.Many2one(
        "account.account",
        string="IRRF Liability Account",
        domain="[('company_ids', 'in', id)]",
        help="Liability account ('IRRF to pay') used both on the negative "
        "withholding line of the author's bill and on the government bill "
        "lines, so the liability is born at withholding and cleared when the "
        "tax is paid.",
    )
    contract_tax_product_id = fields.Many2one(
        "product.product",
        string="IRRF Product",
        domain="[('company_id', 'in', (id, False))]",
        help="Product set on every IRRF line: the withholding line of the "
        "author's bill and the government bill lines. Only labels the line "
        "(reports, budgets); the account stays the IRRF liability account "
        "above. Empty = lines without product.",
    )
    contract_tax_journal_id = fields.Many2one(
        "account.journal",
        string="Tax Bill Journal",
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]",
        help="Purchase journal of the IRRF vendor bill. Empty = company "
        "default purchase journal.",
    )
    contract_tax_due_day = fields.Integer(
        string="Tax Due Day",
        default=20,
        help="Day of the following month when the withheld IRRF is due "
        "(DARF).",
    )

    def _contract_tax_line_vals(self):
        """Account and product shared by every IRRF line. The account is
        given explicitly, so the product never moves the line to its own
        expense account."""
        self.ensure_one()
        vals = {"account_id": self.contract_tax_account_id.id}
        if self.contract_tax_product_id:
            vals["product_id"] = self.contract_tax_product_id.id
        return vals
