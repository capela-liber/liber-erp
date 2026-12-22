# -*- coding: utf-8 -*-
"""O frete grátis deixa de ser lido como desconto dos livros (20/11/2026).

Há loja que manda o frete grátis como frete E desconto do mesmo valor. O
Relatório rateava esse desconto nos livros, e o pedido ficava com as
linhas negativas e a venda a 100% de desconto (R$ 0 no Painel), com a nota no
valor certo.

Aqui se recalculam as medidas das linhas desses pedidos e se regrava o
desconto dos pedidos de venda deles. A fatura não se toca: nasce do XML.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    pedidos = env['olist.order'].with_context(active_test=False).search([
        ('valor_frete', '>', 0), ('valor_desconto', '>', 0)])
    pedidos = pedidos.filtered(lambda p: not p._desconto_de_mercadoria())
    linhas = pedidos.line_ids
    modelo = env['olist.order.line']
    for nome in ('valor_total', 'valor_desconto', 'valor_liquido'):
        env.add_to_compute(modelo._fields[nome], linhas)
    linhas.flush_recordset()
    vendas = pedidos.filtered(
        lambda p: p.sale_order_id and not p.e_bonificacao
    )._acertar_desconto_no_pedido()
    _logger.info("Olist: frete grátis fora do desconto em %s pedido(s), "
                 "%s linha(s) do Relatório e %s linha(s) de venda.",
                 len(pedidos), len(linhas), len(vendas))
