# -*- coding: utf-8 -*-
"""As regras da praça deixam de tirar o que a pessoa da casa já tinha.

Elas moram em `<data noupdate="1">` (security/fair_staff.xml), e o `-u` pula
esse bloco inteiro num banco que já tem os registros -- abrir a trava em
`ir_model_data` não adianta, quem decide é o bloco. Então o `domain_force`
novo é gravado aqui, LIDO DO PRÓPRIO XML: ele continua sendo a única fonte, e
banco novo e banco migrado ficam com o mesmo texto.
"""
from lxml import etree

from odoo import SUPERUSER_ID, api
from odoo.tools.misc import file_path


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    arvore = etree.parse(file_path('liber_fairs_pos/security/fair_staff.xml'))
    velhas = []
    for registro in arvore.xpath("//record[@model='ir.rule']"):
        nome = registro.get('id')
        if not nome.startswith('rule_fair_'):
            continue
        dominio = registro.xpath("string(field[@name='domain_force'])").strip()
        regra = env.ref('liber_fairs_pos.%s' % nome, raise_if_not_found=False)
        if not regra:
            continue
        if regra.domain_force != dominio:
            regra.domain_force = dominio
        if 'user.fair_' not in regra.domain_force:
            velhas.append(nome)
    if velhas:
        raise RuntimeError(
            "liber_fairs_pos: regras da praça sem a pergunta ao usuário "
            "depois da migração: %s" % ', '.join(velhas))
