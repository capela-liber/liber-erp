# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """PoS accruals booked before this bridge existed carry no source
    company: stamp them, then let the intercompany sync charge them."""
    lines = env["account.analytic.line"].sudo().search(
        [("edlab_source_pos_line_id", "!=", False)])
    if not lines:
        return
    lines._compute_edlab_source_company_id()
    lines.flush_recordset(["edlab_source_company_id"])
    royalties = env["edlab.contract.royalty.line"].sudo().search(
        [("analytic_account_id", "in", lines.account_id.ids)])
    royalties._edlab_sync_interco_charge()
