# -*- coding: utf-8 -*-
{
    'name': "Fairs — o caixa leva o canal de vendas da feira",
    'summary': "A venda do caixa da feira entra na Análise de Vendas pelo canal da feira",
    'description': """
A ponte entre o caixa da feira e o módulo de Vendas.

A feira tem um canal de vendas (o campo "Canal" da ficha), e o caixa do
Ponto de Venda tem uma equipe de vendas (campo do `pos_sale`, do núcleo). As
duas coisas não se conheciam: a venda do balcão entrava na Análise de Vendas
sem canal nenhum, e por isso não aparecia em "Vendido pelos pedidos, por
canal" nem em "Principais canais" do painel de Vendas.

O que esta ponte faz:

  - o caixa da feira **nasce** com o canal da feira;
  - trocar o canal na ficha da feira troca o dos caixas dela, e o das
    vendas já feitas por eles;
  - na instalação, os caixas e as vendas que já existiam ganham o canal da
    feira a que pertencem — só onde estava vazio.

Instala-se sozinha onde houver `liber_fairs_pos` e `pos_sale`.
""",
    'author': 'EdLab Press',
    'category': 'Inventory',
    'version': '19.0.1.0.0',
    'license': 'AGPL-3',
    'depends': ['liber_fairs_pos', 'pos_sale'],
    'data': [],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'auto_install': True,
    'application': False,
}
