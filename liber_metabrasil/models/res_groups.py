# -*- coding: utf-8 -*-
"""A ponte com o `liber_roles`: quem confirma o pedido de impressão.

A régua (direção, 18/12/2026): o PO é do Compras -- o Financeiro/Assistente
--, e o Comercial/Gerente confirma o de
dropship, que nasce da venda. A Direção recebe o nível de cima porque o
liber_roles exige que ela alcance tudo o que qualquer função alcança.

Mora aqui, e não no liber_roles, pelo motivo do `liber_support`: uma linha lá
faria do liber_roles dependente da Meta Brasil.
"""

from odoo import api, models

#: perfil do liber_roles -> grupo da Meta Brasil que ele recebe
CONCESSOES = {
    'liber_roles.group_financeiro_assistente': 'group_metabrasil_print',
    'liber_roles.group_comercial_gerente': 'group_metabrasil_print_dropship',
    'liber_roles.group_direcao': 'group_metabrasil_print',
}


class ResGroups(models.Model):
    _inherit = 'res.groups'

    @api.model
    def _liber_metabrasil_ligar_nos_papeis(self):
        """`(4, ...)`: incremental, sobrevive a um `-u liber_roles`."""
        for xmlid_perfil, nivel in CONCESSOES.items():
            perfil = self.env.ref(xmlid_perfil, raise_if_not_found=False)
            grupo = self.env.ref('liber_metabrasil.%s' % nivel,
                                 raise_if_not_found=False)
            if perfil and grupo:
                perfil.write({'implied_ids': [(4, grupo.id)]})
