# -*- coding: utf-8 -*-
from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.tools import float_round


class EdlabContract(models.Model):
    _inherit = "edlab.contract"

    def _prepare_royalty_bill_vals(self, partner, items, company):
        """Withhold the IRRF on the author's bill as a negative line.

        Opt-in: only when the company's tax settings (authority + liability
        account) are configured. The line hits the 'IRRF to pay' liability
        account, so the bill books gross expense / net payable / IRRF
        liability - the government tax bill later clears that liability.
        """
        vals = super()._prepare_royalty_bill_vals(partner, items, company)
        if not (company.contract_tax_partner_id and company.contract_tax_account_id):
            return vals
        gross = sum(owed for _line, owed in items)
        # The IRRF is due on what the author receives IN THE MONTH, all
        # contracts together: one bill per contract, each taxed alone, gave
        # every contract its own simplified discount and deductible (too
        # little withheld, and the bills
        # disagreed with the statement, which taxes the total). Each bill
        # withholds the tax on the month's running total minus what the
        # author's earlier bills of the month already withheld.
        prev_gross, prev_irrf = self._edlab_month_royalty_bills_totals(
            partner, company, vals.get("invoice_date"))
        irrf = self.env["edlab.irrf.table"]._irrf_for_partner(
            partner, prev_gross + gross, vals.get("invoice_date")
        ) - prev_irrf
        if float_round(irrf, precision_digits=2) <= 0:
            return vals
        vals["invoice_line_ids"].append(
            (0, 0, {
                "name": _("IRRF withheld - %s") % partner.name,
                "quantity": 1.0,
                "price_unit": -irrf,
                **company._contract_tax_line_vals(),
                "tax_ids": [(6, 0, [])],
                "edlab_irrf_withholding": True,
            })
        )
        return vals

    def _edlab_month_royalty_bills_totals(self, partner, company, bill_date):
        """Gross royalties and IRRF already on this author's other royalty
        bills of the same month (not cancelled), in this company."""
        bill_date = bill_date or fields.Date.context_today(self)
        first = bill_date.replace(day=1)
        lines = self.env["account.move.line"].sudo().search([
            ("move_id.move_type", "=", "in_invoice"),
            ("move_id.state", "!=", "cancel"),
            ("move_id.partner_id", "=", partner.id),
            ("move_id.company_id", "=", company.id),
            ("move_id.invoice_date", ">=", first),
            ("move_id.invoice_date", "<", first + relativedelta(months=1)),
            "|", ("edlab_royalty_line_id", "!=", False),
            ("edlab_irrf_withholding", "=", True),
        ])
        gross = sum(lines.filtered("edlab_royalty_line_id").mapped("price_subtotal"))
        irrf = -sum(lines.filtered("edlab_irrf_withholding").mapped("price_subtotal"))
        return gross, irrf

    def action_generate_royalty_bills(self):
        """Bills generated together split the author's IRRF in proportion
        to their gross. Each bill was born with the
        month's running tax minus the earlier bills' (right in total, but the
        split followed the generation order: one contract withheld 27,5%
        and the other 17,8%). Bills of the month already existing before this
        run keep their tax; only the new ones share what is left."""
        Move = self.env["account.move"]
        before = self.edlab_bill_ids
        res = super().action_generate_royalty_bills()
        created = (self.edlab_bill_ids - before).filtered(
            lambda m: m.state == "draft")
        for key in {(m.partner_id, m.company_id) for m in created}:
            Move._edlab_split_irrf_by_gross(created.filtered(
                lambda m: (m.partner_id, m.company_id) == key))
        return res
