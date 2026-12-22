# -*- coding: utf-8 -*-
"""Refaz a classificação de todos os pedidos.

A 1.3.0 passou a enxergar a entrega e a confirmação da FICHA de bonificação.
Campo guardado não se refaz sozinho no -u: sem isto as bonificações já
despachadas continuariam "críticas" até alguém tocar no pedido.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    pedidos = env['olist.order'].with_context(active_test=False).search([])
    env.add_to_compute(env['olist.order']._fields['monitor_etapa'], pedidos)
    pedidos.flush_recordset()
