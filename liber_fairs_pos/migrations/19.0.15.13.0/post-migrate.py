# -*- coding: utf-8 -*-
"""Quem já foi escalado em feira recebe a marca de equipe.

A marca nasce na escala (`_conceder`). Quem trabalhou feira antes dela existir
voltou do evento como usuário interno comum: sem a marca, a home dessa pessoa
continuaria cheia até a próxima escala. Dar a marca a quem também é da casa
não muda nada: a home só encolhe para quem não tem outro papel.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    marca = env.ref('liber_fairs_pos.group_fair_crew')
    pessoas = env['event.fair.cashier'].search([]).user_id \
        .filtered(lambda u: marca not in u.group_ids)
    if pessoas:
        pessoas.write({'group_ids': [(4, marca.id)]})
        print('marca de equipe: %s' % ', '.join(pessoas.mapped('login')))
