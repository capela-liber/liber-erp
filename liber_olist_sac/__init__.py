# -*- coding: utf-8 -*-
from . import models
from . import wizard


def post_init_hook(env):
    """Cada conta Olist nasce no SAC com o seu `sac@` (pedido do dono:
    "esse kanban vai receber um e-mail específico, como padrão")."""
    env['olist.account'].with_context(active_test=False).search(
        [])._sac_cria_alias_padrao()
