# -*- coding: utf-8 -*-
"""A sale of 10, 6 on the shelf: 6 ship, 4 stay as a backorder."""


def sale_world(env, user=None):
    company = env.company
    customer = env['res.partner'].create({
        'name': "Leitora do Aviso", 'street': "Rua C, 30",
        'zip': '01001-000', 'city': "São Paulo"})
    book = env['product.product'].create({
        'name': "Livro do Aviso", 'type': 'consu', 'is_storable': True,
        'list_price': 50.0, 'invoice_policy': 'order'})
    warehouse = env['stock.warehouse'].search(
        [('company_id', '=', company.id)], limit=1)
    env['stock.quant']._update_available_quantity(
        book, warehouse.lot_stock_id, 6)
    so = env['sale.order'].create(dict({
        'partner_id': customer.id,
        'order_line': [(0, 0, {'product_id': book.id, 'product_uom_qty': 10,
                               'price_unit': 45.0})]},
        **({'user_id': user.id} if user else {})))
    so.action_confirm()
    picking = so.picking_ids
    picking.action_assign()
    picking.move_ids.picked = True
    picking._action_done()
    backorder = so.picking_ids - picking
    return so, book, picking, backorder
