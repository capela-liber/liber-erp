# -*- coding: utf-8 -*-
{
    'name': 'Copyright Contracts - PoS x Intercompany',
    'version': '19.0.1.0.0',
    'summary': 'Counter sales of a sister company are charged back like invoices',
    'description': """
Bridge between the PoS royalties and the intercompany charge.

One company holds the contracts (Hedra) while a sister company sells at the
counter (EdLab at the fairs). The intercompany layer charges the selling
company for the royalties its sales accrued, keyed on the accrual's source
company -- which it reads from the source INVOICE line. A PoS accrual has no
invoice line, so it was never charged. This module stamps the source company
from the PoS order too, and the existing draft accumulator, mirror bill and
markup take it from there.

Installs itself when both modules are present.
""",
    'author': 'EdLab Press',
    'category': 'Sales/Contracts',
    'depends': ['liber_copyright_contracts_pos', 'liber_copyright_contracts_intercompany'],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'auto_install': True,
    'application': False,
    'license': 'AGPL-3',
}
