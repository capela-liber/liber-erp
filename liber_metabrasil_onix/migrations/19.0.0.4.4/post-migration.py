# -*- coding: utf-8 -*-
"""Duas mudanças de nome que a atualização sozinha não leva ao português,
porque o -u não sobrescreve tradução já gravada (16/12/2026):

* o menu dos envios saiu de Metabooks > Envios à Metabrasil para o app
  próprio, Meta Brasil > Envios;
* a empresa se escreve Meta Brasil, separado (Jorge).

Recarrega as traduções do módulo por cima das antigas.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    langs = [code for code, _name in env['res.lang'].get_installed()]
    env['ir.module.module']._load_module_terms(
        ['liber_metabrasil_onix'], langs, overwrite=True)
