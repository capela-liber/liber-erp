# -*- coding: utf-8 -*-
{
    'name': "Olist: SAC",
    'summary': "Atendimento dos pedidos do Olist: quadro colorido, e-mail do "
               "SAC no pedido e respostas por modelo",
    'description': """Nasceu em 15/12/2026, a pedido do dono: o atendimento
dos pedidos do Olist passa a ser feito DENTRO do Odoo, na gaveta SAC.

* **Quadro (kanban)** no Acompanhamento, ao lado da lista, do pivô e do
  gráfico. A cor do cartão é a gravidade (vermelho Crítico, laranja Alerta,
  verde No prazo, azul Aguardando o cliente); o envelope diz que o cliente
  escreveu e ninguém respondeu.
* **E-mail do SAC**: cada conta Olist ganha um endereço (``sac@`` do domínio
  da empresa, por padrão). O e-mail que chega cai no histórico do PEDIDO —
  achado pelo número no assunto ou pelo e-mail do comprador. O que não se
  acha vai para "E-mails sem pedido", de onde se vincula num clique.
* **Respostas por modelo**, parametrizadas: o pedido desmembrado (backorder)
  com a previsão da segunda remessa em dias úteis, o código de rastreio,
  o atraso na saída e a confirmação de entrega. Os textos são modelos de
  e-mail comuns do Odoo: a casa edita sem programar.

Não escreve no Olist e não muda a regra do acompanhamento: lê o que o
liber_olist_monitor calcula.
""",
    'author': "EdLab",
    'category': 'Services/Support',
    'version': '19.0.1.5.2',
    'license': 'AGPL-3',
    'depends': ['liber_olist_monitor', 'mail', 'sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/sac_security.xml',
        'data/mail_template_data.xml',
        'views/olist_order_views.xml',
        'views/olist_sac_avulso_views.xml',
        'views/olist_account_views.xml',
        'views/mail_template_views.xml',
        'views/mail_compose_message_views.xml',
        'wizard/olist_sac_responder_views.xml',
        'views/sac_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_olist_sac/static/src/scss/sac.scss',
            'liber_olist_sac/static/src/js/sac_kanban_tour.js',
            'liber_olist_sac/static/src/js/sac_baixa_tour.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'application': False,
}
