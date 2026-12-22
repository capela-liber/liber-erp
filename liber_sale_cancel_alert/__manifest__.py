# -*- coding: utf-8 -*-
{
    'name': "Sale: Delivery Cancelled Alert",
    'summary': "Warns sales when someone cancels a delivery of a sale by hand",
    'description': """Somebody cancels a backorder, or validates a delivery with
"no backorder", and the books silently stop shipping. Nothing told sales.

This module records each such cancellation on the sale and shows it as a red
banner until sales dismisses it: who cancelled, when, on which delivery, and
what will not ship. A "Delivery cancelled" filter finds them all.

Not counted, because the cancellation already has an owner: the sale itself
being cancelled, sales lowering a quantity, and the depot-shortage dropship.
""",
    'author': "EdLab",
    'category': 'Sales/Sales',
    'version': '19.0.1.0.0',
    'license': 'AGPL-3',
    'depends': ['sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/sale_order_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_sale_cancel_alert/static/src/js/sale_cancel_alert_tour.js',
        ],
    },
    'installable': True,
}
