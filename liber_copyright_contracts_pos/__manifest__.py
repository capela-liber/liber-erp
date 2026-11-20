# -*- coding: utf-8 -*-
{
    'name': 'Copyright Contracts - Point of Sale',
    'version': '19.0.1.0.0',
    'summary': 'Royalties accrue on Point of Sale counter sales too',
    'description': """
Point of Sale bridge for copyright contracts.

The royalty engine reads customer invoices. A Point of Sale ticket that is
not invoiced (the fair counter, the bookshop) never becomes one, so its
copies earned no royalty. This module feeds those sales to the same engine:

* Paid/posted PoS orders WITHOUT an invoice accrue like an invoice line
  (same tier, base, term and special-sales rules). Invoiced PoS orders are
  left out: their invoice already accrues.
* Invoices and PoS tickets share ONE cumulative quantity per work, in date
  order, so the tier is the same whichever document recorded the sale.
* PoS returns (negative quantity) do not deduct, mirroring credit notes.
* The accruals count in the payment cutoff, the author's statement, the bill
  and the Royalty Debts report.
""",
    'author': 'EdLab Press',
    'category': 'Sales/Contracts',
    'depends': ['liber_copyright_contracts_analytics', 'point_of_sale'],
    'data': [
        'views/account_analytic_line_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_copyright_contracts_pos/static/src/js/pos_royalty_tour.js',
        ],
    },
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'auto_install': True,
    'application': False,
    'license': 'AGPL-3',
}
