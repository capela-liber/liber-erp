# -*- coding: utf-8 -*-
{
    'name': 'Copyright Contracts - Author Book Purchases',
    'version': '19.0.1.6.3',
    'summary': 'Authors buy books at the author price list and pay with '
               'their royalties (offset on the author bill)',
    'description': """
Author purchases for copyright contracts.

An author (or the heir who took over the contract line) buys the house's
books through an ordinary sales order, and pays with the royalties the house
owes them.

* **"Authors" price list** shipped with the module: a global percentage
  (30%) plus a rule only this module knows, **"Only the buyer's own works"**
  (50%), that applies to the works the buyer holds under a contract in force.
  It is set per company in Settings and suggested by the contract's button.
* **"Paid with royalties" journal**, created per company with its offset
  account: registering an invoice payment with it marks the invoice paid and
  moves the debt to the offset account. Only a beneficiary of a contract in
  force (same company) may pay that way.
* **Offset on the author bill**: Generate Royalty Bills withholds the IRRF on
  the GROSS royalties first, then deducts the pending purchases (never below
  zero; the rest waits for the next bill). Posting the bill reconciles the
  offset account.
* **"Author purchases"** smart button on the contract, and a **book
  purchases** section in the royalty statement.
""",
    'author': 'EdLab Press',
    'category': 'Sales/Contracts',
    'depends': ['liber_copyright_contracts_taxes', 'sale'],
    'data': [
        'data/author_pricelist.xml',
        'security/author_purchase_rules.xml',
        'views/contract_views.xml',
        'views/account_move_views.xml',
        'views/pricelist_views.xml',
        'views/res_config_settings_views.xml',
        'report/royalty_statement_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_copyright_contracts_author_purchase/static/src/js/author_purchase_tour.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'license': 'AGPL-3',
}
