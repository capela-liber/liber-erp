# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """Make the feature work out of the box, visibly configured.

    Every company with a chart of accounts gets the "Paid with royalties"
    journal and its offset account, and every company shows the "Authors"
    price list in Settings. An empty setting reads as "not configured" --
    the licensing module learnt that the hard way."""
    pricelist = env.ref(
        "liber_copyright_contracts_author_purchase.pricelist_authors",
        raise_if_not_found=False)
    for company in env["res.company"].sudo().search([]):
        if pricelist and not company.contract_author_pricelist_id:
            company.contract_author_pricelist_id = pricelist
        company._edlab_ensure_purchase_journal()
