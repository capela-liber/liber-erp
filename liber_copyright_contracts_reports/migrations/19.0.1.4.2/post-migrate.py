# -*- coding: utf-8 -*-
"""The statement's paper format is noupdate, so the new header spacing
(equal to the top margin, see res_company._edlab_sync_statement_paperformat)
only reaches an existing database through this sync. It keeps the
letterhead height the company already set."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search(
        [("edlab_statement_header_height", ">", 0)], order="write_date, id")
    (companies or env.company)._edlab_sync_statement_paperformat()
