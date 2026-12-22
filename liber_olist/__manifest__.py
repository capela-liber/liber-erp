# -*- coding: utf-8 -*-
{
    'name': "Olist Integration",
    'summary': "Pull NFe XMLs from Olist/Tiny into nfe_xml",
    'description': """Olist as an ADAPTER, not as the system of record.

Odoo is the canonical ledger; Olist is one of several sources that can feed it
a fiscal document (an XML), exactly like a manual upload does. Removing this
module removes the integration and leaves the ledger intact - which is the whole
point: the previous fiscal stack became a black box we could not walk away from.

One account record per Olist account (the group runs several companies), each
bound to an Odoo company. A note is only imported if its XML names that
company's CNPJ.
""",
    'author': "EdLab",
    'category': 'Accounting',
    'version': '19.0.16.18.0',
    'license': 'AGPL-3',
    # `liber_metabooks_integration` porque a casa decidiu (17/08/2026) o que é o
    # CATÁLOGO: livro Metabooks do tipo pbook. Sem ele, "o que é nosso e ainda
    # não está no Olist" trazia 3.632 registros no staging -- serviços
    # editoriais, retirada de lucros e o catálogo de distribuição inteiro.
    'depends': ['liber_nfe_xml', 'liber_metabooks_integration'],
    'data': [
        # O XML dos GRUPOS vem antes do CSV: o ir.model.access referencia o
        # group_olist_operador, e o Odoo carrega na ordem escrita aqui — na
        # ordem inversa o módulo nem instala ("No matching record found for
        # external id 'group_olist_operador'").
        'security/olist_security.xml',
        'security/ir.model.access.csv',
        'views/olist_menus.xml',
        'views/olist_account_views.xml',
        'views/res_config_settings_views.xml',
        'views/olist_channel_views.xml',
        'views/olist_product_views.xml',
        'views/olist_catalog_views.xml',
        'views/olist_absent_views.xml',
        'views/olist_order_views.xml',
        'views/product_views.xml',
        'data/olist_cron.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_olist/static/src/js/despacho_tour.js',
            'liber_olist/static/src/js/relatorio_tour.js',
            'liber_olist/static/src/js/despacho_comercial_tour.js',
            'liber_olist/static/src/js/nota_do_olist_tour.js',
            'liber_olist/static/src/js/vendas_list.js',
            'liber_olist/static/src/xml/vendas_list.xml',
            'liber_olist/static/src/js/relatorio_clientes_tour.js',
        ],
        # O gráfico do Odoo 19 mora no bundle preguiçoso: a visão que herda
        # dele tem de ir junto, ou o módulo nem resolve a importação.
        'web.assets_backend_lazy': [
            'liber_olist/static/src/js/relatorio_graph.js',
        ],
    },
    'application': False,
}
