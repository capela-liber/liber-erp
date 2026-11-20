# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import fields


class PosRoyaltyMixin:
    """A contract (10 copies at 7%, then 8%), its analytic account, and a
    PoS counter with an open session to sell from."""

    @classmethod
    def _setup_pos_royalty(cls):
        today = fields.Date.today()
        cls.author = cls.env["res.partner"].create({"name": "Autora do Balcão"})
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Fatura"})
        cls.book = cls.env["product.template"].create({
            "name": "Livro do Balcão", "type": "consu", "list_price": 10.0,
            "available_in_pos": True, "taxes_id": [(6, 0, [])]})
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=30),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id,
                "product_id": cls.book.id,
                "tier_ids": [
                    (0, 0, {"qty_from": 0, "qty_to": 10, "percentage": 7.0}),
                    (0, 0, {"qty_from": 11, "qty_to": 0, "percentage": 8.0}),
                ],
            })],
        })
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()
        cls.account = cls.royalty.analytic_account_id
        cls.config = cls.env["pos.config"].create({"name": "Balcão DA (teste)"})
        cls.pos_session = cls.env["pos.session"].create({"config_id": cls.config.id})
        cls.pos_session.action_pos_session_open()

    @classmethod
    def _pos_sale(cls, qty, price=10.0, days_ago=0, state="paid", discount=0.0):
        # Noon, so the São Paulo day and the UTC day are the same.
        when = datetime.combine(
            fields.Date.today() - timedelta(days=days_ago), time(15, 0))
        subtotal = qty * price * (1 - discount / 100.0)
        return cls.env["pos.order"].create({
            "session_id": cls.pos_session.id,
            "company_id": cls.env.company.id,
            "date_order": when,
            "lines": [(0, 0, {
                "product_id": cls.book.product_variant_id.id,
                "qty": qty, "price_unit": price, "discount": discount,
                "price_subtotal": subtotal, "price_subtotal_incl": subtotal})],
            "amount_total": subtotal, "amount_tax": 0.0,
            "amount_paid": subtotal, "amount_return": 0.0,
            "state": state,
        })
