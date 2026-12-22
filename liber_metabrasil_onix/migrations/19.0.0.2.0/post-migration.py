# -*- coding: utf-8 -*-
"""A situação passou a valer só para livro impresso (pbook).

O campo é armazenado e a regra dele mudou: sem recomputar, e-books e bens
que não são livro continuariam "Faltando" até alguém mexer neles.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    products = env['product.template'].with_context(active_test=False).search([])
    env.add_to_compute(products._fields['metabrasil_files_state'], products)
    products.flush_recordset(['metabrasil_files_state'])
