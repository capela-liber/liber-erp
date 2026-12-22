{
    'name': 'Monthly Accounting Package',
    'summary': "Check the month, pack it and mail it to the accountant",
    'description': """
The monthly close, done by the system instead of by hand.

Every month someone exports a few lists to a spreadsheet, saves the XML files
and mails the lot to the accountant. Done by hand it breaks in a way nobody
can see: the list view exports the PAGE it has loaded, eighty records, and the
spreadsheet that arrives looks complete. The accountant checks a month that is
only half there and finds nothing wrong, because nothing looks wrong.

This module makes the month a record instead of a routine:

* it CHECKS the period first -- drafts still open, posted invoices with no
  XML, XML with no invoice, gaps in the numbering, bank statements missing,
  entries that do not balance -- and says so before anything is sent;
* it PACKS one ZIP per company and month: the XML files, the three
  spreadsheets the accountant is used to (receipts, payables, revenue), whole
  and not truncated, plus a reconciliation sheet tying the invoices to the
  XML files;
* it MAILS the package, with the figures written in the body of the message,
  so the accountant reads what the ZIP should contain and can say when it
  does not;
* it KEEPS the proof: what was sent, by whom, when, and in which version. A
  corrected package is version 2, and nobody has to guess which one is on the
  other side.

Nothing comes back through this module: the flow is one way, by design.
""",
    'version': '19.0.1.3.0',
    'category': 'Accounting/Accounting',
    'author': 'EdLab Press',
    'website': 'https://liber.edlab.press',
    'license': 'AGPL-3',
    'depends': ['account', 'liber_nfe_xml'],
    'data': [
        'security/ir.model.access.csv',
        'security/accounting_close_rules.xml',
        'data/mail_template.xml',
        'views/accounting_close_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_accounting_close/static/src/js/accounting_close_tour.js',
        ],
    },
    'installable': True,
}
