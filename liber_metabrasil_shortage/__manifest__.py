# -*- coding: utf-8 -*-
{
    'name': "Meta Brasil: Depot Shortage to Dropship",
    'summary': "The depot refuses a shortage; it comes back to sales as a new "
               "order locked to Meta Brasil dropship",
    'description': """
When the depot finds that part of a confirmed order is not on the shelf, it
used to have two bad options: hold the whole delivery, or take the order apart
by hand. Now it refuses the shortage. The delivery shrinks to what is reserved
and ships; the original order shrinks with it; and the refused quantity comes
back to sales as a NEW order, linked to the original, already locked to the
Meta Brasil dropship route. Sales quotes Meta's freight and confirms, or
cancels -- the shortage never goes back to the depot by this road.

The depot never decides dropship, freight or invoicing: those stay with sales,
on the flow liber_metabrasil already runs at order time. Each order line has a
single destination, which also avoids Odoo's mixed stock/dropship line, where
the dropshipped quantity hides the warehouse move and a later edit duplicates
the delivery.
    """,
    'author': "EdLab Press",
    'category': 'Inventory/Inventory',
    'version': '19.0.1.2.1',
    'license': 'AGPL-3',
    'depends': [
        'liber_metabrasil',
        'sale_stock',
        'stock_dropshipping',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/shortage_refuse_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/shortage_report_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_metabrasil_shortage/static/src/js/shortage_tour.js',
        ],
    },
    'installable': True,
    'application': False,
}
