# -*- coding: utf-8 -*-
from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _post_load_data(self, template_code, company, template_data):
        """A company whose chart arrives AFTER this module (a new company, or
        a fresh database where the generic chart installs last) gets the
        "Paid with royalties" journal and the author price list too -- the
        install hook only saw the companies that already had a chart."""
        res = super()._post_load_data(template_code, company, template_data)
        company = company.sudo()
        pricelist = self.env.ref(
            "liber_copyright_contracts_author_purchase.pricelist_authors",
            raise_if_not_found=False)
        if pricelist and not company.contract_author_pricelist_id:
            company.contract_author_pricelist_id = pricelist
        company._edlab_ensure_purchase_journal()
        return res
