# -*- coding: utf-8 -*-
"""An Olist order of 10, invoiced as Olist does, 6 on the shelf."""

QUOTE = {'shippingCarrier': [
    {'name': "Jadlog", 'cnpj': '11222333000144', 'code': 7,
     'shippingServices': [{'code': 71, 'price': '23.50', 'days': '5'}]},
], 'totalWeight': 1.2, 'totalVolumes': 1}


import json

ENTREGA = {'nome_destinatario': "Ana Leitora", 'endereco': "Rua das Palmeiras",
           'numero': '45', 'complemento': "apto 12", 'bairro': "Santa Cecília",
           'cep': '01226-010', 'cidade': "São Paulo", 'uf': 'SP',
           'fone': '11 99999-0000'}


def olist_world(env, invoiced=True, address_in_odoo=True):
    company = env.company
    printer = env['res.partner'].create({
        'name': "Meta Brasil (olist)", 'company_type': 'company'})
    company.write({
        'metabrasil_enabled': True, 'metabrasil_mode': 'test',
        'metabrasil_test_api_url': 'https://api.invalid/pod-api',
        'metabrasil_access_key': 'chave', 'metabrasil_partner_id': printer.id,
        'metabrasil_simulate_orders': True,
        'metabrasil_send_status_mails': False,
        'metabrasil_auto_validate_picking': False,
    })
    company.partner_id.write({
        'street': "Av. do Trabalho, 450", 'street2': "Vila Guilherme",
        'zip': '02060-000', 'city': "São Paulo"})
    customer = env['res.partner'].create(dict({
        'name': "Ana Leitora", 'email': 'ana@cliente.example.com'},
        **({'street': "Rua C, 30", 'street2': "Centro", 'zip': '01001-000',
            'city': "São Paulo"} if address_in_odoo else {})))
    book = env['product.product'].create({
        'name': "Livro do Olist", 'type': 'consu', 'is_storable': True,
        'list_price': 50.0, 'barcode': '9786500000024',
        'invoice_policy': 'order',
        'seller_ids': [(0, 0, {'partner_id': printer.id, 'price': 12.0})]})
    warehouse = env['stock.warehouse'].search(
        [('company_id', '=', company.id)], limit=1)
    env['stock.quant']._update_available_quantity(
        book, warehouse.lot_stock_id, 6)
    so = env['sale.order'].create({
        'partner_id': customer.id, 'client_order_ref': 'OLIST-900',
        'order_line': [(0, 0, {'product_id': book.id, 'product_uom_qty': 10,
                               'price_unit': 45.0})]})
    so.action_confirm()
    if invoiced:
        so._create_invoices().action_post()   # the Olist note covers it all
    env['olist.account'].search([]).write({'active': False})
    account = env['olist.account'].create({
        'name': "Olist Dropship", 'company_id': company.id,
        'token': "TOKEN-D", 'read_only': True, 'stock_reserve': 0})
    olist = env['olist.order'].create({
        'account_id': account.id, 'olist_id': 'OL-900', 'numero': '900',
        'valor': so.amount_total, 'situacao': "Aprovado",
        'cliente_nome': "Ana Leitora",
        'cliente_email': 'ana@cliente.example.com',
        'data_pedido': '2026-12-10', 'detalhe_lido_em': '2026-12-10 12:00:00',
        'sale_order_id': so.id,
        'raw_json': json.dumps({'numero': '900', 'endereco_entrega': ENTREGA}),
        'line_ids': [(0, 0, {'codigo': book.barcode, 'descricao': book.name,
                             'quantidade': 10, 'valor_unitario': 45.0,
                             'product_id': book.id})]})
    # the depot ships what it has; Odoo keeps the rest as a backorder
    picking = so.picking_ids
    picking.action_assign()
    picking.move_ids.picked = True
    picking._action_done()
    backorder = so.picking_ids - picking
    return so, olist, book, picking, backorder


def refuse(env, backorder):
    wizard = env['liber.shortage.refuse'].create({'picking_id': backorder.id})
    wizard._load_lines()
    wizard.action_confirm()
    return env['sale.order'].search([('shortage_picking_id', '=', backorder.id)])
