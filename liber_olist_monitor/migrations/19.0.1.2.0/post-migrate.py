# -*- coding: utf-8 -*-
"""Refaz a classificação de todos os pedidos.

A 1.2.0 mudou as chaves da gravidade (entrou "5_sem_confirmacao" e o
encerrado virou "6_encerrado"). O -u apaga do banco o valor de seleção que
deixou de existir e não refaz campo guardado por conta própria: sem isto os
pedidos encerrados ficariam com a gravidade vazia.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    pedidos = env['olist.order'].with_context(active_test=False).search([])
    env.add_to_compute(env['olist.order']._fields['monitor_etapa'], pedidos)
    pedidos.flush_recordset()
