# -*- coding: utf-8 -*-
{
    'name': 'Olist: SAC pelo Atendimento',
    'version': '19.0.1.0.0',
    'summary': 'O comprador do Olist que escreve ao comercial@ cai no pedido dele, não num chamado',
    'description': """
Ponte entre o SAC do Olist e o Atendimento
==========================================

Muitos compradores já escreviam para o comercial@, que abre chamado no
Atendimento. Com esta ponte (pedido do dono, 16/12/2026):

* **E-mail novo** de um comprador do Olist para qualquer equipe do
  Atendimento vai direto ao **histórico do pedido**, como no sac@, e não abre
  chamado. Resposta a um chamado que já existe continua no chamado.
* **Comprador** é quem tem o e-mail de um pedido do Olist em andamento, ou
  feito nos últimos 180 dias. Endereços da casa (usuários internos e os
  domínios de e-mail das empresas) nunca contam: compra de teste não desvia
  o e-mail da equipe.
* Com mais de um pedido, desempata o número citado no assunto (o do Olist
  ou o da loja, "#2534"); sem número, o mais recente em andamento.
* No chamado, o botão **Levar ao pedido** muda a conversa inteira para o
  pedido e fecha o chamado com uma nota.
* Na instalação, os chamados **abertos** de compradores vão para os pedidos.
  Os resolvidos e fechados ficam no Atendimento.

Instala-se sozinha quando o SAC do Olist e o Atendimento estão instalados.
""",
    'author': 'EdLab Press',
    'website': 'https://edlab.press',
    'category': 'Sales',
    'license': 'AGPL-3',
    'depends': ['liber_olist_sac', 'liber_support'],
    'auto_install': True,
    'data': [
        'views/support_ticket_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_olist_sac_support/static/src/js/sac_support_tour.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
}
