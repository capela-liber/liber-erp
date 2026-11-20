# -*- coding: utf-8 -*-
"""An author with a contract in force (10% per copy), IRRF wired at a manual
10%, and R$ 1.000 of royalties already accrued from a paid sale. No demo."""
from datetime import timedelta

from odoo import Command, fields


class AuthorPurchaseCommon:
    @classmethod
    def _setup_author(cls):
        today = fields.Date.today()
        cls.company = cls.env.company
        cls.journal = cls.company._edlab_ensure_purchase_journal()
        cls.offset_account = cls.company.contract_purchase_account_id
        cls.pricelist = cls.env.ref(
            "liber_copyright_contracts_author_purchase.pricelist_authors")
        cls.company.contract_author_pricelist_id = cls.pricelist
        # IRRF wired, so the bill carries the withholding line.
        gov = cls.env["res.partner"].create({"name": "Receita Federal (teste)"})
        irrf_account = cls.env["account.account"].create({
            "name": "IRRF a recolher (teste)", "code": "IRRFT01",
            "account_type": "liability_current",
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.company.write({
            "contract_tax_partner_id": gov.id,
            "contract_tax_account_id": irrf_account.id,
        })
        cls.author = cls.env["res.partner"].create({
            "name": "Patativa do Assaré",
            "edlab_irrf_mode": "manual",
            "edlab_irrf_percentage": 10.0,
        })
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Cliente"})
        cls.stranger = cls.env["res.partner"].create({"name": "Leitor sem contrato"})
        cls.own_book = cls._book("Cante lá que eu canto cá", 100.0)
        cls.other_book = cls._book("Outro livro da casa", 100.0)
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=60),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [Command.create({
                "partner_id": cls.author.id,
                "product_id": cls.own_book.id,
                "tier_ids": [Command.create({
                    "qty_from": 0, "qty_to": 0, "percentage": 10.0})],
            })],
        })
        cls.contract.action_validate()
        cls.royalty = cls.contract.royalty_line_ids
        cls.royalty.action_create_analytic_account()

    @classmethod
    def _book(cls, name, price):
        return cls.env["product.template"].create({
            "name": name, "type": "consu", "list_price": price,
            "invoice_policy": "order", "taxes_id": [Command.clear()],
        })

    # -- helpers ----------------------------------------------------------
    def _accrue_royalties(self, copies=100):
        """A bookshop buys `copies` x R$ 100 of the author's work, pays, and
        the contract books 10% of it."""
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.own_book.product_variant_id.id,
                "quantity": copies, "price_unit": 100.0,
                "tax_ids": [Command.clear()],
            })],
        })
        move.action_post()
        self._pay(move)
        self.contract.action_fill_royalty_lines()

    def _order(self, buyer, lines, pricelist=None):
        """lines: [(product.template, qty)]"""
        return self.env["sale.order"].create({
            "partner_id": buyer.id,
            "pricelist_id": (pricelist or self.pricelist).id,
            "order_line": [Command.create({
                "product_id": tmpl.product_variant_id.id,
                "product_uom_qty": qty,
                "tax_ids": [Command.clear()],
            }) for tmpl, qty in lines],
        })

    def _buy_with_royalties(self, buyer, lines):
        order = self._order(buyer, lines)
        order.action_confirm()
        invoice = order._create_invoices()
        invoice.action_post()
        self._pay(invoice, journal=self.journal)
        return invoice

    def _invoice(self, buyer, lines, post=True, discount=0.0):
        """The commercial team's way: an ordinary customer invoice.
        lines: [(product.template, qty)]"""
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": buyer.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": tmpl.product_variant_id.id,
                "quantity": qty,
                "price_unit": tmpl.list_price,
                "discount": discount,
                "tax_ids": [Command.clear()],
            }) for tmpl, qty in lines],
        })
        if post:
            move.action_post()
        return move

    def _pay(self, move, journal=None):
        vals = {"journal_id": journal.id} if journal else {}
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=move.ids,
        ).create(vals)._create_payments()

    def _bill(self, contract=None):
        contract = contract or self.contract
        contract.action_generate_royalty_bills()
        return contract.edlab_bill_ids.filtered(lambda b: b.state != "cancel")
