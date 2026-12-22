# -*- coding: utf-8 -*-
"""The statement's paper format (noupdate) gains 10 mm side margins, out of
the strip the printer cannot reach. The sync writes them, keeping the
letterhead height the company already set; the envelope window is measured
from the sheet's edge and the margin comes off it in _edlab_envelope_window,
so the address stays where the window is."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search(
        [("edlab_statement_header_height", ">", 0)], order="write_date, id")
    (companies or env.company)._edlab_sync_statement_paperformat()
