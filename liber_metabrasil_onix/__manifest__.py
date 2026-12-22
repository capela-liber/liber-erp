# -*- coding: utf-8 -*-
{
    'name': "Meta Brasil: metadados e arquivos",
    'summary': "Which PDFs are the book's cover and body for Meta Brasil",
    'description': """
The first half of the Meta Brasil catalogue integration (ONIX metadata plus
cover and body PDFs over SFTP): deciding, book by book, which files go.

The house keeps contracts, covers, bodies and everything else linked to the
same product (the "Files" smart button of liber_cloud_files), and that stays
as it is. Two fields in the Purchase tab, "Cover" and "Body", point at one of
those files each. A person chooses; nothing is inferred at send time. A book
going to Meta Brasil is serious, and a contract must never be mistaken for a
body because it happened to be linked to the same title.

What the module guesses, it guesses once and only without doubt: on install
(and on demand from the product list) a field is filled only when exactly one
PDF linked to the book carries CAPA (or MIOLO) as a word of its name. Two
candidates -- versions, variants, a second title linked by mistake -- leave the
field empty for a human.

Only printed books (Metabooks type pbook) get the section and a state. The
"Files incomplete" filter, next to the other Meta Brasil filters, lists every
printed book missing its cover or body. The PoD tag is deliberately not the
criterion: the printer only quotes what it already received, so a new title
would never show up.

"Send files to Meta Brasil" (gear menu of the book, Action menu of the list):
a window checks each selected book (pbook, valid ISBN, chosen PDFs still the
book's own) and lists the blocked ones with the reason; "Generate .zip"
downloads the chosen PDFs through the folder's read gate, refuses anything
that is not a PDF, renames them ISBN_CAPA.pdf / ISBN_MIOLO.pdf and packs them.
Each package is a Meta Brasil Send (MB/2026/0001) with one line per file --
book, name at Meta Brasil, original name, revision -- so "which body does
Meta Brasil have?" has an answer. Until the SFTP access exists, the package is
uploaded by hand in the portal and the person marks the send as sent.

Metadata, reactivate, unavailable and cancel (gear menu, list Action menu)
write the day's ONIX_ / UNAVAILABLE_ / CANCELLED_ XML: a window checks each
book (measures, pages, price, paper in Meta Brasil's closed list, cover and
body chosen) and leaves the blocked ones out with the reason. A second send
of the same operation on the same day gathers the earlier books into one file,
because a second file of the day overwrites the first at Meta Brasil. Marking
a send as sent sets each book's Situation at Meta Brasil; a cancel also clears
the marketplace box. Delivery by hand (download, portal) or by SFTP, switched
on in Settings > Meta Brasil > Metadata and files (SFTP), with a Test SFTP
button; the fields are the liber_metabrasil_onix.sftp_* system parameters.
Copies of production keep it off.

The ONIX layout follows Meta Brasil's written specification (ONIX 3 with their
adaptations); every tag name is in services/onix_metabrasil.py, to be checked
against their sample XML. The flap size is not sent until they give its tag.
    """,
    'author': "EdLab Press",
    'category': 'Inventory/Purchase',
    'version': '19.0.0.5.1',
    'license': 'AGPL-3',
    'depends': [
        'purchase',
        'liber_cloud_files',
        'liber_metabooks_integration',  # pbook: only the printed book goes
        'liber_metabrasil',
        'liber_print_quote',  # papel do miolo, cores, orelha
    ],
    'data': [
        'security/metabrasil_groups.xml',
        'security/ir.model.access.csv',
        'security/metabrasil_security.xml',
        'data/ir_sequence.xml',
        'data/ir_cron.xml',
        'views/product_template_views.xml',
        'views/metabrasil_send_views.xml',
        'views/res_config_settings_views.xml',
        'data/liber_roles_bridge.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_metabrasil_onix/static/src/js/metabrasil_action_menu.js',
            'liber_metabrasil_onix/static/src/js/metabrasil_files_tour.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
