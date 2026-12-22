# -*- coding: utf-8 -*-
from odoo import models


class SaleReport(models.Model):
    """The counter sale, readable by the Sales dashboard.

    `pos_sale` unions the PoS order lines into the sales analysis, and fills
    with NULL every additional column it does not know. `order_date` is ours
    (`liber_sales_dashboard`), so it came out NULL -- and the dashboard period
    filter runs on it. A whole fair sold through registers (Feira da USP,
    25-29/11/2026) was in the report and in no period of the dashboard.
    """
    _inherit = 'sale.report'

    # The core writes the PoS SELECT in one f-string and offers no hook for
    # the two amounts below. Textual replacement, each one checked: if the
    # core rewords the sentence, this fails loudly instead of silently
    # sending the fairs back to "Open orders".
    _POS_SWAPS = (
        ("(CASE WHEN pos.account_move IS NULL "
         "THEN SUM(l.price_subtotal) ELSE 0 END)",
         "(0)"),
        ("(CASE WHEN pos.account_move IS NOT NULL "
         "THEN SUM(l.price_subtotal) ELSE 0 END)",
         "(SUM(l.price_subtotal))"),
    )

    def _sql_pos_order_date(self):
        return ("(pos.date_order AT TIME ZONE 'UTC' AT TIME ZONE '%s')::date"
                % self._user_timezone())

    def _available_additional_pos_fields(self):
        available = super()._available_additional_pos_fields()
        available['order_date'] = self._sql_pos_order_date()
        return available

    def _select_pos(self):
        """A counter sale is closed at the counter: sold = invoiced.

        The core calls it "to invoice" until an `account.move` exists. For a
        fair that would be the whole sale, forever, under "Open orders" --
        money that is already in the drawer.
        """
        select_ = super()._select_pos()
        for before, after in self._POS_SWAPS:
            if before not in select_:
                raise AssertionError(
                    "sale.report: the core reworded %r; counter sales would "
                    "go back to 'to invoice'" % before)
            select_ = select_.replace(before, after)
        return select_

    def _group_by_pos(self):
        # `pos.date_order` is already grouped by the core; the expression
        # over it is listed so Postgres does not have to infer it.
        return super()._group_by_pos() + ",\n            " \
            + self._sql_pos_order_date()
