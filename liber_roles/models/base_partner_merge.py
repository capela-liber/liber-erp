# -*- coding: utf-8 -*-
"""Fundir contatos com e-mails diferentes, sem ser Administrador.

O Merge de contatos (`base.partner.merge.automatic.wizard`) abre para quem tem
`base.group_partner_manager` -- todo Gerente da casa, pela régua do contato.
Mas o `_merge` do core só pula as "checagens extras" para o Administrador, e a
única checagem extra é a do e-mail: todas as fichas têm de ter o mesmo. Uma
ficha sem e-mail ao lado de outra com e-mail já conta como diferente -- e é
exatamente a duplicata comum do autor, cadastrado uma vez pelo contrato e
outra pela nota.

Quem tem `liber_roles.group_fundir_contatos` (o Jurídico/Gerente, desde
18/12/2026) passa por essa checagem. As outras travas do core não dependem de
`extra_checks` e continuam: no máximo 3 fichas por vez, nada de fundir pai com
filho, nada de fundir fichas ligadas a mais de um usuário.
"""

from odoo import models

MERGE_GROUP = 'liber_roles.group_fundir_contatos'


class BasePartnerMergeAutomaticWizard(models.TransientModel):
    _inherit = 'base.partner.merge.automatic.wizard'

    def _merge(self, partner_ids, dst_partner=None, extra_checks=True):
        if extra_checks and self.env.user.has_group(MERGE_GROUP):
            extra_checks = False
        return super()._merge(partner_ids, dst_partner=dst_partner,
                              extra_checks=extra_checks)
