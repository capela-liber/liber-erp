# -*- coding: utf-8 -*-
{
    'name': "Meta Brasil Shortage: Olist",
    'summary': "Depot shortage dropship on Olist orders: the Olist invoice "
               "stays whole, and the SAC sees the second package",
    'description': """Bridge between liber_metabrasil_shortage and the Olist SAC.

An Olist order arrives with its fiscal note already issued for everything.
When the depot sends part of it to Meta Brasil dropship:

* the original sale stays whole -- it is the fiscal document, equal to the
  Olist order -- and the attached order only delivers, never invoices;
* Meta's delivery counts as delivered on the original;
* the Olist order shows the SAC a Dropship block: the attached order, where
  the print order stands, its tracking and the absorbed freight; the pending
  items say what comes straight from the printer;
* a reply template tells the customer the second package comes straight
  from the printer, in another box, with another tracking code.
""",
    'author': "EdLab",
    'category': 'Sales/Sales',
    'version': '19.0.1.1.0',
    'license': 'AGPL-3',
    'depends': ['liber_metabrasil_shortage', 'liber_olist_sac'],
    'auto_install': True,
    'data': [
        'data/mail_template_data.xml',
        'views/olist_order_views.xml',
        'views/sale_order_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_metabrasil_shortage_olist/static/src/scss/dropship.scss',
            'liber_metabrasil_shortage_olist/static/src/js/shortage_olist_tour.js',
        ],
    },
    'installable': True,
}
