# -*- coding: utf-8 -*-
"""A ponte com o `liber_roles`: quem fala com a Meta Brasil.

A régua (direção, 18/12/2026): o Editorial é o único departamento que lida com
ARQUIVOS; Marketing e Editorial lidam com METADADOS. O Assistente editorial já
envia arquivos -- não há degrau de aprovação entre escolher a capa e mandá-la.

A concessão mora aqui, e não no `implied_ids` do liber_roles, pelo mesmo
motivo do `liber_support`: uma linha lá faria do liber_roles dependente deste
módulo, e um `-u liber_roles` numa base sem a Meta Brasil iria querer
instalá-la. A seta se inverte: este módulo se pendura no liber_roles se ele
existir. A Direção recebe o nível de cima porque o liber_roles tem um teste
que exige que ela alcance tudo o que qualquer função alcança.
"""

from odoo import api, models

#: perfil do liber_roles -> grupo da Meta Brasil que ele recebe
CONCESSOES = {
    'liber_roles.group_editorial_assistente': 'group_metabrasil_files',
    'liber_roles.group_marketing_assistente': 'group_metabrasil_metadata',
    'liber_roles.group_direcao': 'group_metabrasil_files',
    # A conta de demonstração abre o app em leitura: quem barra a escrita é o
    # próprio liber_roles (ir_model_access), não a falta do grupo.
    'liber_roles.group_visitante': 'group_metabrasil_metadata',
}


class ResGroups(models.Model):
    _inherit = 'res.groups'

    @api.model
    def _liber_metabrasil_onix_ligar_nos_papeis(self):
        """`(4, ...)`: incremental, sobrevive a um `-u liber_roles`. Os
        Gerentes herdam pelo Assistente que já implicam."""
        for xmlid_perfil, nivel in CONCESSOES.items():
            perfil = self.env.ref(xmlid_perfil, raise_if_not_found=False)
            grupo = self.env.ref('liber_metabrasil_onix.%s' % nivel,
                                 raise_if_not_found=False)
            if perfil and grupo:
                perfil.write({'implied_ids': [(4, grupo.id)]})
