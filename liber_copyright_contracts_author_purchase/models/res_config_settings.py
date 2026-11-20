# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    contract_author_pricelist_id = fields.Many2one(
        related="company_id.contract_author_pricelist_id", readonly=False)
    contract_purchase_journal_id = fields.Many2one(
        related="company_id.contract_purchase_journal_id", readonly=False)
    contract_purchase_account_id = fields.Many2one(
        related="company_id.contract_purchase_account_id", readonly=False)

    def action_edlab_create_purchase_journal(self):
        """Settings button: create the journal and account for this company
        (for a company whose chart came after the module)."""
        self.company_id._edlab_ensure_purchase_journal()
        return {"type": "ir.actions.client", "tag": "reload"}
