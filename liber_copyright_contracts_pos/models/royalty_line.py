# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.fields import Domain

# A PoS ticket carries a datetime; the royalty entry, a date. The day of the
# sale is the day at the counter, not the UTC day (a 22h sale in São Paulo is
# already "tomorrow" in UTC). Users without a timezone fall back to the house's.
HOUSE_TZ = "America/Sao_Paulo"


class EdlabContractRoyaltyLine(models.Model):
    _inherit = "edlab.contract.royalty.line"

    def _edlab_pos_line_domain(self):
        """PoS lines whose copies earn this line's royalty.

        Paid or posted orders, never invoiced (an invoiced order accrues
        through its invoice; counting both would pay twice), positive
        quantity (returns do not deduct, mirroring credit notes), and only
        from the companies whose invoices this contract reads (the
        intercompany layer narrows that through the invoice domain)."""
        self.ensure_one()
        domain = [
            ("product_id.product_tmpl_id", "=", self.product_id.id),
            ("order_id.state", "in", ("paid", "done")),
            ("order_id.account_move", "=", False),
            ("qty", ">", 0),
            ("price_subtotal", "!=", 0),
        ]
        for leaf in self.contract_id._edlab_royalty_invoice_domain():
            if isinstance(leaf, (list, tuple)) and leaf[0] == "company_id":
                domain.append(("order_id.company_id", leaf[1], leaf[2]))
        return domain

    def _edlab_extra_sale_items(self):
        items = super()._edlab_extra_sale_items()
        contract = self.contract_id
        tz = self.env.user.tz or HOUSE_TZ
        lines = self.env["pos.order.line"].sudo().search(
            self._edlab_pos_line_domain())
        empty_team = self.env["crm.team"]
        for line in lines:
            order = line.order_id.with_context(tz=tz)
            day = fields.Datetime.context_timestamp(order, order.date_order).date()
            if not contract._edlab_in_term(day):
                continue
            team = order.crm_team_id if "crm_team_id" in order._fields else empty_team
            items.append({
                "date": day,
                "seq": (1, line.id),
                "quantity": line.qty,
                "price_unit": line.price_unit,
                "price_subtotal": line.price_subtotal,
                "discount": line.discount,
                "team": team,
                "product": line.product_id,
                "ref": order.name,
                "source_vals": {"edlab_source_pos_line_id": line.id},
                "exists_domain": [("edlab_source_pos_line_id", "=", line.id)],
            })
        return items

    def _edlab_accrual_entry_domain(self):
        """PoS accruals are accruals: the payment cutoff settles them, the
        bill pays them and the statement lists them."""
        self.ensure_one()
        return list(Domain.OR([
            super()._edlab_accrual_entry_domain(),
            [("account_id", "=", self.analytic_account_id.id),
             ("edlab_source_pos_line_id", "!=", False)],
        ]))
