# -*- coding: utf-8 -*-
"""The counter sale in the Sales dashboard.

What is proved here is the claim the bridge exists for: a sale made at a
Point of Sale register is summed by the "Orders" side of the dashboard, in
the period of the day it happened, and as a closed sale. The domains come
from the JSON that goes to the screen, as in `liber_sales_dashboard`.
"""
import base64
import json
from datetime import datetime, time, timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "liber_sales_dashboard_pos")
class TestCounterSales(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "America/Sao_Paulo"
        painel = cls.env.ref(
            "spreadsheet_dashboard_sale.spreadsheet_dashboard_sales")
        cls.planilha = json.loads(base64.b64decode(
            painel.spreadsheet_binary_data))
        cls.livro = cls.env["product.product"].create({
            "name": "Livro do balcão do painel", "type": "consu",
            "list_price": 50.0, "available_in_pos": True,
            "taxes_id": [(6, 0, [])]})
        cls.canal = cls.env["crm.team"].create({"name": "Feiras do painel"})
        cls.config = cls.env["pos.config"].create({
            "name": "Balcão do painel (teste)",
            "crm_team_id": cls.canal.id})
        cls.sessao = cls.env["pos.session"].create(
            {"config_id": cls.config.id})
        cls.sessao.action_pos_session_open()

    def _venda(self, qty, quando=None, state="paid"):
        quando = quando or datetime.combine(fields.Date.today(), time(15, 0))
        total = 50.0 * qty
        return self.env["pos.order"].create({
            "session_id": self.sessao.id,
            "company_id": self.env.company.id,
            "date_order": quando,
            "lines": [(0, 0, {
                "product_id": self.livro.id, "qty": qty, "price_unit": 50.0,
                "price_subtotal": total, "price_subtotal_incl": total})],
            "amount_total": total, "amount_tax": 0.0,
            "amount_paid": total, "amount_return": 0.0,
            "state": state,
        })

    def _pivo(self, nome):
        for pivo in self.planilha["pivots"].values():
            if pivo["name"] == nome:
                return pivo
        self.fail("the dashboard lost the pivot %r" % nome)

    def _soma(self, campo, extra):
        self.env.flush_all()
        dominio = list(self._pivo("Pedidos por mês")["domain"]) + [
            ("product_id", "=", self.livro.id)] + extra
        [(total,)] = self.env["sale.report"]._read_group(
            dominio, aggregates=[campo + ":sum"])
        return total or 0.0

    def test_counter_sale_is_summed_on_its_day(self):
        """Happy path: the period filter of the dashboard finds the sale."""
        self._venda(3)
        hoje = fields.Date.today()
        self.assertEqual(
            self._soma("price_subtotal", [("order_date", "=", hoje)]), 150.0)
        # The period filter is matched on `order_date`: that is the column
        # that has to be filled, and the JSON has to keep saying so.
        cadeias = {m["chain"] for m in
                   self._pivo("Pedidos por mês")["fieldMatching"].values()}
        self.assertIn("order_date", cadeias)

    def test_counter_sale_carries_the_register_channel(self):
        self._venda(1)
        self.assertEqual(
            self._soma("price_subtotal", [("team_id", "=", self.canal.id)]),
            50.0)

    def test_counter_sale_is_closed_not_open(self):
        """Sold = invoiced, nothing to invoice: the fair is not an open order."""
        self._venda(2)
        self.assertEqual(self._soma("untaxed_amount_invoiced", []), 100.0)
        self.assertEqual(self._soma("untaxed_amount_to_invoice", []), 0.0)

    def test_late_night_sale_stays_on_the_local_day(self):
        """Edge: 23h in São Paulo is already tomorrow in UTC."""
        dia = fields.Date.today() - timedelta(days=3)
        # 23:00 in São Paulo (UTC-3) = 02:00 UTC of the next day.
        self._venda(1, quando=datetime.combine(
            dia + timedelta(days=1), time(2, 0)))
        self.assertEqual(
            self._soma("price_subtotal", [("order_date", "=", dia)]), 50.0)
        self.assertEqual(
            self._soma("price_subtotal",
                       [("order_date", "=", dia + timedelta(days=1))]), 0.0)

    def test_cancelled_and_unfinished_sales_do_not_count(self):
        """Error case: what was not sold is not in the dashboard."""
        self._venda(4, state="cancel")
        self._venda(5, state="draft")
        self.assertEqual(self._soma("price_subtotal", []), 0.0)

    def test_core_rewording_fails_loudly(self):
        """If the core changes the sentence, the swap must not pass silently."""
        Report = type(self.env["sale.report"])
        original = Report._POS_SWAPS
        self.addCleanup(setattr, Report, "_POS_SWAPS", original)
        Report._POS_SWAPS = (("a sentence the core never wrote", "x"),)
        with self.assertRaises(AssertionError):
            self.env["sale.report"]._select_pos()
