# -*- coding: utf-8 -*-
"""O endereço solto do contador vira CONTATO.

Até a 19.0.1.0.0 o destinatário era um `Char` em `res.company`. Virou um
`res.partner`, porque um escritório de contabilidade tem nome, documento e
histórico do que lhe foi mandado -- e uma string não guarda nada disso.

A coluna antiga continua no banco (o Odoo não derruba coluna de campo
removido, só tira o NOT NULL), então dá para ler dali e não perder o que já
estava configurado. Quem já tem contato escolhido não é tocado.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    # A assinatura é `(cr, version)` -- o Odoo 19 recusa `(env, version)` com
    # TypeError na carga do módulo. O env se monta aqui porque criar contato
    # é trabalho de ORM, não de INSERT à mão.
    cr.execute("""
        SELECT column_name FROM information_schema.columns
         WHERE table_name = 'res_company' AND column_name = 'accountant_email'
    """)
    if not cr.fetchone():
        return

    cr.execute("""
        SELECT id, accountant_email FROM res_company
         WHERE accountant_email IS NOT NULL AND accountant_email <> ''
           AND accountant_id IS NULL
    """)
    linhas = cr.fetchall()
    if not linhas:
        return

    env = api.Environment(cr, SUPERUSER_ID, {})
    Partner = env['res.partner']
    for company_id, endereco in linhas:
        endereco = endereco.strip()
        # Reaproveitar o contato que já existe é o certo: criar um segundo
        # "LC Assessoria" com o mesmo e-mail partiria o histórico em dois.
        contato = Partner.search([('email', '=ilike', endereco)], limit=1)
        if not contato:
            contato = Partner.create({
                'name': endereco,
                'email': endereco,
                'company_type': 'company',
            })
            _logger.info("fechamento: contato criado para %s", endereco)
        env['res.company'].browse(company_id).accountant_id = contato.id
        _logger.info("fechamento: empresa %s -> contato %s (%s)",
                     company_id, contato.display_name, endereco)
