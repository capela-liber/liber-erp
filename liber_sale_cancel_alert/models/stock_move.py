# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _cancel_alert_watched(self):
        """Moves of a confirmed sale whose cancellation nobody owns.

        Skipped when the cancellation already has an owner: the sale being
        cancelled (sale_stock passes skip_cancel_activity), sales lowering
        a quantity, and the shortage dropship (liber_no_cancel_alert)."""
        ctx = self.env.context
        if ctx.get('skip_cancel_activity') or ctx.get('liber_no_cancel_alert'):
            return self.browse()
        return self.filtered(
            lambda m: m.state not in ('done', 'cancel')
            and m.sale_line_id
            and m.picking_code == 'outgoing'
            and m.sale_line_id.order_id.state == 'sale')

    def _cancel_alert_record(self, lost):
        """lost: {move: quantity that will not ship}. One alert per sale
        and delivery."""
        groups = defaultdict(list)
        for move, qty in lost.items():
            if move.product_uom.compare(qty, 0.0) > 0:
                groups[(move.sale_line_id.order_id, move.picking_id)].append(
                    (move, qty))
        alerts = self.env['liber.delivery.cancel.alert'].sudo()
        for (sale, picking), items in groups.items():
            alerts.create({
                'sale_id': sale.id,
                'picking_id': picking.id,
                'user_id': self.env.uid,
                'summary': '\n'.join(
                    "%g × %s" % (qty, move.product_id.display_name)
                    for move, qty in items),
            })

    def _action_cancel(self):
        watched = self._cancel_alert_watched()
        demand = {m: m.product_uom_qty for m in watched}
        res = super()._action_cancel()
        self._cancel_alert_record(
            {m: q for m, q in demand.items() if m.state == 'cancel'})
        return res

    def _action_done(self, cancel_backorder=False):
        """Validated with "no backorder": what was not picked is dropped --
        cancelled when nothing was picked, the demand shrunk otherwise."""
        if not cancel_backorder:
            return super()._action_done(cancel_backorder=cancel_backorder)
        watched = self._cancel_alert_watched()
        demand = {m: m.product_uom_qty for m in watched}
        res = super(StockMove, self.with_context(liber_no_cancel_alert=True)
                    )._action_done(cancel_backorder=cancel_backorder)
        lost = {}
        for move, before in demand.items():
            shipped = move.quantity if move.state == 'done' else 0.0
            lost[move] = before - shipped
        self._cancel_alert_record(lost)
        return res
