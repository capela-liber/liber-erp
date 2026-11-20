# -*- coding: utf-8 -*-
from . import models

DEBTS_DOMAIN = (
    "['|', ('edlab_source_move_line_id', '!=', False), "
    "('edlab_payment_cutoff_line_id', '!=', False)]"
)


def uninstall_hook(env):
    """Give the Royalty Debts action back its original domain: the one this
    module writes names edlab_source_pos_line_id, which dies with it."""
    action = env.ref(
        "liber_copyright_contracts_analytics.action_edlab_royalty_debts",
        raise_if_not_found=False)
    if action:
        action.domain = DEBTS_DOMAIN
