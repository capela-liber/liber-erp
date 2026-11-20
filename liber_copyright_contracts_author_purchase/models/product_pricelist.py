# -*- coding: utf-8 -*-
"""A price-list rule that knows who is buying.

Core price-list rules look at the product, never at the buyer. The house's
author policy needs one that does: "the buyer's own works at 50%". The sales
order line passes the buyer down (``edlab_buyer`` in the price-list kwargs);
the price list turns it into the set of works the buyer holds under a
contract in force, and the rule flagged ``edlab_own_works_only`` matches
only those. Without a buyer (a quotation on screen before the customer is
set, a report) the rule simply never matches.
"""
from odoo import api, fields, models


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _compute_price_rule(self, products, quantity, *, currency=None, uom=None,
                            date=False, compute_price=True, **kwargs):
        buyer = kwargs.pop("edlab_buyer", None)
        company = kwargs.pop("edlab_company", None) or self.env.company
        this = self
        if buyer and "edlab_buyer_work_ids" not in self.env.context:
            works = buyer._edlab_royalty_lines_in_force(company=company).product_id
            this = self.with_context(edlab_buyer_work_ids=tuple(works.ids))
        return super(ProductPricelist, this)._compute_price_rule(
            products, quantity, currency=currency, uom=uom, date=date,
            compute_price=compute_price, **kwargs)

    def _get_applicable_rules(self, products, date, **kwargs):
        """"Own works" rules first: they are the exception to the catalogue
        rule, and core's order (by id) would otherwise let whichever rule
        was created last win."""
        rules = super()._get_applicable_rules(products, date, **kwargs)
        return rules.sorted(lambda r: not r.edlab_own_works_only)


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    edlab_own_works_only = fields.Boolean(
        string="Only the buyer's own works",
        help="This rule applies only to the works the buyer (or the heir who "
        "took over the contract line) holds under a copyright contract in "
        "force. Other books fall to the next rule.",
    )

    def _is_applicable_for(self, product, qty_in_product_uom):
        res = super()._is_applicable_for(product, qty_in_product_uom)
        if not res or not self.edlab_own_works_only:
            return res
        works = self.env.context.get("edlab_buyer_work_ids") or ()
        template = product if product._name == "product.template" else product.product_tmpl_id
        return template.id in works

    @api.depends("edlab_own_works_only")
    def _compute_name(self):
        """Say it in the rule's label too, or the list shows two identical
        "All products" lines with different discounts."""
        super()._compute_name()
        for item in self.filtered("edlab_own_works_only"):
            item.name = self.env._("Buyer's own works")
