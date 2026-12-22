# -*- coding: utf-8 -*-
{
    'name': "Olist: acompanhamento dos pedidos",
    'summary': "Onde cada pedido do Olist está, e qual passou do prazo",
    'description': """Protótipo (12/12/2026) nascido da auditoria dos pedidos.

A auditoria mostrou que a "situação" do Olist não prova se o pacote saiu: o
mesmo pedido já faturado e com rastreio volta a "Aprovado" lá. Este módulo
classifica cada pedido pela EVIDÊNCIA que o Odoo tem — nota, entrega da casa
validada, "Entregue" — e marca o que passou do prazo de cada etapa.

Só acrescenta: campos calculados no pedido, prazos na conta Olist, uma tela
(lista, quadro kanban colorido pela gravidade, pivô e gráfico) e um cron
diário que refaz a contagem dos dias. Não escreve no Olist, não
manda e-mail e não muda o fluxo de despacho do liber_olist.
""",
    'author': "EdLab",
    'category': 'Accounting',
    'version': '19.0.1.12.0',
    'license': 'AGPL-3',
    'depends': ['liber_olist'],
    'data': [
        'security/ir.model.access.csv',
        'security/monitor_security.xml',
        'views/olist_account_views.xml',
        'views/olist_order_views.xml',
        'views/olist_order_tempo_views.xml',
        'views/res_partner_views.xml',
        'data/monitor_cron.xml',
    ],
    'assets': {
        # A tabela dinâmica do Odoo 19 mora no pacote carregado sob demanda;
        # quem a estende tem de morar junto, ou o backend inteiro não sobe.
        'web.assets_backend_lazy': [
            'liber_olist_monitor/static/src/js/tempos_pivot.js',
        ],
        'web.assets_backend': [
            'liber_olist_monitor/static/src/js/acompanhamento_tour.js',
            'liber_olist_monitor/static/src/js/tempos_tour.js',
            'liber_olist_monitor/static/src/js/vip_tour.js',
        ],
    },
    'application': False,
}
