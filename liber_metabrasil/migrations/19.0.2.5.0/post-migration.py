# -*- coding: utf-8 -*-
"""O nome da empresa é Meta Brasil, separado (Jorge, 16/12/2026).

Os textos do módulo já dizem Meta Brasil. Falta o que está gravado no banco
e que a atualização não reescreve: as tarefas agendadas e os modelos de
e-mail (dados noupdate), e as traduções em português já carregadas (o -u
não sobrescreve tradução existente). Nomes técnicos (metabrasil_*, a API,
pod.metabrasil.com.br) não mudam.
"""
import re

from odoo import SUPERUSER_ID, api

PALAVRA = re.compile(r'\bMetabrasil\b')
CAMPOS = {
    'ir.cron': ['name'],
    'mail.template': ['name', 'subject', 'body_html'],
}


def renomear(env, modulo):
    langs = [code for code, _name in env['res.lang'].get_installed()]
    dados = env['ir.model.data'].search([
        ('module', '=', modulo), ('model', 'in', list(CAMPOS))])
    for dado in dados:
        registro = env[dado.model].browse(dado.res_id).exists()
        if not registro:
            continue
        for lang in langs:
            local = registro.with_context(lang=lang)
            vals = {}
            for campo in CAMPOS[dado.model]:
                valor = local[campo]
                if isinstance(valor, str) and PALAVRA.search(valor):
                    vals[campo] = PALAVRA.sub('Meta Brasil', valor)
            if vals:
                local.write(vals)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    renomear(env, 'liber_metabrasil')
    langs = [code for code, _name in env['res.lang'].get_installed()]
    env['ir.module.module']._load_module_terms(
        ['liber_metabrasil'], langs, overwrite=True)
