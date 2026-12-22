# -*- coding: utf-8 -*-
from odoo.addons.liber_sale_cancel_alert.tests.common import sale_world


def olist_world(env):
    so, book, shipped, backorder = sale_world(env)
    env['olist.account'].search([]).write({'active': False})
    account = env['olist.account'].create({
        'name': "Olist Aviso", 'company_id': env.company.id,
        'token': "TOKEN-A", 'read_only': True, 'stock_reserve': 0})
    olist = env['olist.order'].create({
        'account_id': account.id, 'olist_id': 'OL-777', 'numero': '777',
        'valor': so.amount_total, 'situacao': "Aprovado",
        'cliente_nome': "Leitora do Aviso", 'data_pedido': '2026-12-10',
        'detalhe_lido_em': '2026-12-10 12:00:00', 'sale_order_id': so.id})
    return so, olist, backorder
