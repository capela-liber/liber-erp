# -*- coding: utf-8 -*-
"""The 10 mm side margins of 19.0.1.4.3 go back to 0 (the printer's cut is
at the top of the sheet, handled by static/src/css/statement_header.css).
The paper format is noupdate: the sync writes the margins again."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search(
        [("edlab_statement_header_height", ">", 0)], order="write_date, id")
    (companies or env.company)._edlab_sync_statement_paperformat()
