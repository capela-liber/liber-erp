# -*- coding: utf-8 -*-
"""A ação "Fill Metabrasil files (no doubt only)" mudou de nome para entrar
no bloco "Metabrasil: ..." do menu (16/12/2026). A atualização troca o texto
de origem, mas não sobrescreve a tradução já gravada: em português o menu
continuava dizendo "Preencher arquivos Metabrasil (só sem dúvida)", fora do
bloco. Aqui o nome em português é gravado de novo."""
from odoo import SUPERUSER_ID, api

NOMES = {
    'liber_metabrasil_onix.action_metabrasil_autofill_files':
        'Meta Brasil: preencher capa e miolo (só sem dúvida)',
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    if not env['res.lang']._lang_get('pt_BR'):
        return
    for xmlid, nome in NOMES.items():
        acao = env.ref(xmlid, raise_if_not_found=False)
        if acao:
            acao.with_context(lang='pt_BR').name = nome
