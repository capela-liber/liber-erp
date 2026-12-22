# -*- coding: utf-8 -*-
from odoo import fields, models


class OlistOrderColuna(models.Model):
    """Uma coluna do quadro do Acompanhamento, criada pela equipe.

    O módulo não traz coluna nenhuma (pedido do dono, 15/12/2026: "deixa sem
    coluna e a turma cria, como num projeto"). A etapa e a gravidade já dizem
    onde o pedido ESTÁ; a coluna diz o que a equipe está FAZENDO com ele —
    "a responder", "esperando livro", "falar com a transportadora".
    """
    _name = 'olist.order.coluna'
    _description = "Coluna do quadro de pedidos do Olist"
    _order = 'sequence, id'

    name = fields.Char("Nome", required=True, translate=True)
    sequence = fields.Integer("Sequência", default=10)
    fold = fields.Boolean(
        "Dobrada no quadro",
        help="Coluna dobrada ocupa só uma faixa estreita: bom para o que já "
             "foi resolvido.")
    active = fields.Boolean(default=True)
