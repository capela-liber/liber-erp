# -*- coding: utf-8 -*-
{
    'name': "PTAX Exchange Rates (Banco Central do Brasil)",
    'summary': "Weekend cron that records the BCB PTAX rate of every active currency",
    'description': """
Odoo Community has no automatic exchange rates (that is an Enterprise
feature). This module fetches the PTAX published by the Banco Central do
Brasil -- the official reference for remittances abroad -- for every active
currency the BCB quotes (USD, EUR, GBP, CHF, JPY, CAD, AUD, DKK, NOK, SEK).

- One rate per business day: the SELL quotation of the CLOSING bulletin
  (falls back to the day's last bulletin when the closing one is missing).
- Rates are GLOBAL (no company): the PTAX is the same for every company of
  the database, and Odoo reads a company-less rate for all of them.
- Rates already on file are never overwritten: a rate typed by hand wins.
- The cron runs daily but only works on weekends: Saturday fetches the past
  week; Sunday retries if Saturday failed; on Monday, if the weekend did not
  record the week, it warns the Administrators channel. A failure on the
  weekend is warned right away too.
- A "Fetch PTAX" button on the currency list does the same on demand.
    """,
    'author': "EdLab Press",
    'category': 'Accounting/Accounting',
    'version': '19.0.1.0.0',
    'license': 'AGPL-3',
    'depends': ['account', 'mail'],
    'data': [
        'data/ir_cron.xml',
        'views/res_currency_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_currency_ptax/static/src/js/ptax_tour.js',
        ],
    },
    'installable': True,
    'application': False,
}
