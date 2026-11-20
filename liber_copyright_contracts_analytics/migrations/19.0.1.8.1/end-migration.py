# -*- coding: utf-8 -*-
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Remove the royalty accruals booked from remessa notes.

    Consignment, bonus and fair-shipment notes are auto-paid out_invoices
    and the engine took them for sales (reported 17/11/2026 from the n-1
    royalty statements; 140 entries, R$ 3.456,18 in prod). The engine now
    skips them; this deletes what they already booked. Entries covered by a
    payment cutoff are kept and logged.

    END-migration, not post: this module does not depend on liber_nfe_remessa,
    so at post-migration time the registry may not have `is_remessa` yet and
    the purge sees nothing. That is exactly what happened in prod on
    17/11/2026 under 19.0.1.8.0 (0 removed, 140 still there). End scripts
    run once every module is loaded.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    removed, kept = env["account.analytic.line"]._edlab_purge_remessa_accruals()
    _logger.info("Royalties: %s accrual(s) from remessa notes removed.", removed)
    if kept:
        _logger.warning(
            "Royalties: %s accrual(s) from remessa notes KEPT because a payment "
            "cutoff already settled them (analytic line ids %s). Review by hand.",
            len(kept), kept.ids)
