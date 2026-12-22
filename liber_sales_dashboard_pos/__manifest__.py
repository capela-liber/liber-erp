# -*- coding: utf-8 -*-
{
    'name': 'Liber Sales Dashboard — Point of Sale',
    'version': '19.0.1.0.0',
    'summary': 'Counter sales show up in the Sales dashboard, on the day they happened',
    'description': """
The bridge between the Sales dashboard and the Point of Sale.

The core already knows how to put a counter sale in the sales analysis
(``pos_sale`` unions the PoS order lines into ``sale.report``). Two things
were still missing for the Sales dashboard of ``liber_sales_dashboard`` to
count them, and the Feira da USP of November 2026 -- sold entirely through
fair registers -- was the sale that did not show up:

* the dashboard period filter runs on ``order_date``, the tz-aware day that
  ``liber_sales_dashboard`` adds, and a PoS line came out with that column
  empty: no date, no period, no sale. The bridge fills it from the PoS
  order date, in the timezone of whoever is looking;
* a counter sale is paid at the counter. The core reports it as "to
  invoice" until an invoice exists, which would park a whole fair under
  "Open orders". Here a PoS line counts as closed: its invoiced amount is
  what was sold, and nothing is left to invoice.

Installs by itself wherever the dashboard and ``pos_sale`` are both
installed. The core Product dashboard needs nothing from here: it filters
by the core ``date`` and already reads every PoS state.
""",
    'author': 'Editora Hedra',
    'website': 'https://liber.edlab.press',
    'category': 'Sales/Sales',
    'license': 'AGPL-3',
    'depends': ['liber_sales_dashboard', 'pos_sale'],
    'data': [],
    'installable': True,
    'auto_install': True,
    'application': False,
}
