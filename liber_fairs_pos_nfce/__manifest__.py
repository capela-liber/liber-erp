# -*- coding: utf-8 -*-
{
    'name': "Fairs — o caixa da feira nasce emitindo NFC-e",
    'summary': "A casa decide uma vez se caixa de feira emite cupom fiscal; a feira herda e o caixa nasce ligado",
    'description': """
A ponte entre o caixa da feira e o cupom fiscal (NFC-e).

A NFC-e liga-se por caixa, e desligada é o padrão. Caixa de feira não se
cria à mão: nasce da ficha da feira, um por operador, na véspera. Sem esta
ponte, alguém tinha de lembrar de abrir cada caixa e marcar "Emite NFC-e"
-- e uma feira inteira podia vender em vários caixas, nenhum deles marcado,
sem um cupom sequer.

O que a ponte faz:

  - **Inventário > Definições > Caixas de feira** ganha "Caixa de feira emite
    NFC-e" e a operação fiscal do cupom, por empresa;
  - toda **feira nova** nasce com o que a empresa decidiu, e a ficha deixa
    desligar: feira em outro estado pode exigir NF-e 55 no lugar do cupom;
  - o **caixa nasce** com a NFC-e e a operação da feira;
  - mudar a marca na ficha muda os caixas que a feira já tem, inclusive com
    caixa aberto -- a marca só é lida na hora de emitir.

Instala-se sozinha onde houver `liber_fairs_pos` e `liber_pos_nfce`.
""",
    'author': 'EdLab Press',
    'category': 'Inventory',
    'version': '19.0.1.0.0',
    'license': 'AGPL-3',
    'depends': ['liber_fairs_pos', 'liber_pos_nfce'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/event_fair_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_fairs_pos_nfce/static/src/js/fair_nfce_tour.js',
        ],
    },
    'installable': True,
    'auto_install': True,
    'application': False,
}
