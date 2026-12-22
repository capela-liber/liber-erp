# -*- coding: utf-8 -*-
"""A etapa "Saiu parcial, falta enviar" nasce já preenchida.

O compute é guardado e só refaz quando um dado do pedido muda; os pedidos que
já têm backorder aberta ficariam em "Com nota, sem baixa" até o cron diário.
Refaz aqui os que estão em andamento - é o mesmo conjunto que o cron refaz.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['olist.order'].cron_monitor_refresh()
