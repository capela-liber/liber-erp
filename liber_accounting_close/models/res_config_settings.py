from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    accountant_id = fields.Many2one(
        related='company_id.accountant_id', readonly=False)
    accountant_email = fields.Char(related='company_id.accountant_email')
    close_include_attachments = fields.Boolean(
        related='company_id.close_include_attachments', readonly=False)
