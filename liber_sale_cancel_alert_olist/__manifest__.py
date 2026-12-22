# -*- coding: utf-8 -*-
{
    'name': "Sale: Delivery Cancelled Alert on Olist",
    'summary': "The Olist order also warns B2C when a delivery is cancelled "
               "by hand",
    'description': """Bridge between liber_sale_cancel_alert and the Olist SAC.

The Olist order of a sale whose delivery was cancelled by hand shows a red
banner with what will not ship, until B2C dismisses it there. Dismissing on
the sale does not clear it here: sales and B2C each act on their side.
A "Envio cancelado" filter finds them all.
""",
    'author': "EdLab",
    'category': 'Sales/Sales',
    'version': '19.0.1.0.0',
    'license': 'AGPL-3',
    'depends': ['liber_sale_cancel_alert', 'liber_olist_sac'],
    'auto_install': True,
    'data': ['views/olist_order_views.xml'],
    'assets': {
        'web.assets_backend': [
            'liber_sale_cancel_alert_olist/static/src/js/cancel_alert_olist_tour.js',
        ],
    },
    'installable': True,
}
