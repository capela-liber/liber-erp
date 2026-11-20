# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    edlab_purchase_offset = fields.Boolean(
        string="Book Purchases Offset",
        copy=False,
        index=True,
        help="Negative line of an author's royalty bill that deducts the books "
        "the author bought and paid with royalties.",
    )


class AccountMove(models.Model):
    _inherit = "account.move"

    # ------------------------------------------------------------------
    # Author purchase: decided by the PAYMENT (18/11/2026)
    # ------------------------------------------------------------------
    # The sale is the commercial team's, an ordinary customer invoice with
    # whatever discount they type. It becomes an author purchase when it is
    # paid through the "Paid with royalties" journal (which only accepts a
    # beneficiary of a contract in force): the payment wizard stamps this
    # marker, and the contract's consult button and the invoice filter read
    # it. No box to tick, no automatic discount -- the house found both
    # unnecessary.
    edlab_author_purchase = fields.Boolean(
        string="Author Purchase",
        copy=False,
        readonly=True,
        tracking=True,
        help="Paid with royalties: the customer is an author who bought the "
        "house's books, deducted on their next royalty bill.",
    )
    # Is the customer an author in force at the invoice's company? Drives the
    # default author discount on screen (and keeps the 19.0.1.1.0 form view
    # validating while an upgrade drops it).
    edlab_author_in_force = fields.Boolean(
        string="Customer is an Author",
        compute="_compute_edlab_author_in_force",
    )

    @api.depends("partner_id", "company_id", "move_type")
    def _compute_edlab_author_in_force(self):
        for move in self:
            move.edlab_author_in_force = bool(
                move.move_type == "out_invoice" and move.partner_id
                and move.partner_id._edlab_royalty_lines_in_force(
                    company=move.company_id))

    # ------------------------------------------------------------------
    # Default author discount, from the "Authors" price list (18/11/2026)
    # ------------------------------------------------------------------
    # The house wants the author policy by default, without a box: when the
    # commercial team picks an author as the customer, the lines take the
    # price list's discounts (own works / catalogue), still editable. Only on
    # SCREEN (onchange): an invoice created by an integration (the site,
    # Olist) already carries what was charged, and a discount added after
    # would make it disagree with the money.
    def _edlab_author_discounts(self):
        """(own works %, catalogue %) from the company's author price list."""
        self.ensure_one()
        pricelist = self.company_id.contract_author_pricelist_id or self.env.ref(
            "liber_copyright_contracts_author_purchase.pricelist_authors",
            raise_if_not_found=False)
        own = other = 0.0
        for item in (pricelist.item_ids if pricelist else []):
            if item.compute_price != "percentage" or item.applied_on != "3_global":
                continue
            if item.edlab_own_works_only:
                own = own or item.percent_price
            else:
                other = other or item.percent_price
        return own, other

    def _edlab_apply_author_discounts(self, only_empty=True):
        """Own works at the own-works rate, every other book at the catalogue
        rate. ``only_empty`` keeps a discount someone typed. A line invoiced
        from a sales order keeps the order's price (an order on the Authors
        list is discounted there already)."""
        for move in self:
            if move.move_type != "out_invoice" or not move.edlab_author_in_force:
                continue
            own, other = move._edlab_author_discounts()
            works = move.partner_id._edlab_royalty_lines_in_force(
                company=move.company_id).product_id
            for line in move.invoice_line_ids:
                if line.display_type != "product" or not line.product_id:
                    continue
                if line.sale_line_ids or (only_empty and line.discount):
                    continue
                line.discount = own if line.product_id.product_tmpl_id in works else other

    def _edlab_clear_author_discounts(self):
        for move in self:
            own, other = move._edlab_author_discounts()
            for line in move.invoice_line_ids:
                if (line.display_type == "product" and not line.sale_line_ids
                        and line.discount and line.discount in (own, other)):
                    line.discount = 0.0

    @api.onchange("partner_id")
    def _onchange_edlab_author_partner(self):
        if self.move_type != "out_invoice":
            return
        if self.edlab_author_in_force:
            self._edlab_apply_author_discounts(only_empty=False)
        else:
            self._edlab_clear_author_discounts()

    @api.onchange("invoice_line_ids")
    def _onchange_edlab_author_lines(self):
        if self.move_type == "out_invoice" and self.edlab_author_in_force:
            self._edlab_apply_author_discounts(only_empty=True)

    def action_post(self):
        """Posting an author bill settles the purchases it deducted: its
        offset line (a credit on the offset account) is reconciled with the
        author's open purchases (debits), oldest first. What the bill could
        not cover stays open for the next one."""
        res = super().action_post()
        for move in self.filtered(lambda m: m.move_type == "in_invoice"):
            credit = move.line_ids.filtered(
                lambda l: l.edlab_purchase_offset and not l.reconciled)
            if not credit:
                continue
            company = move.company_id
            debits = move.commercial_partner_id._edlab_purchase_offset_lines(
                company).filtered(lambda l: l.debit > 0).sorted("date")
            if debits:
                (credit | debits).reconcile()
        return res
