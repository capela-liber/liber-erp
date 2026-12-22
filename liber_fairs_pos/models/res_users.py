# -*- coding: utf-8 -*-
"""Quem é SÓ da praça, e o que cada um já tinha antes da feira.

Entrar na equipe de um evento NUNCA TIRA o que a pessoa já tinha (27/11/2026).

As regras de `fair_staff.xml` prendem a equipe ao evento dela: a atendente vê
a feira dela, o caixa dela, a chegada dela. Elas foram escritas contando com
o Odoo somar com OU as regras dos grupos de cada pessoa -- "quem também é do
Comercial vê o resto por causa do outro grupo". Só que o outro grupo não tem
regra nenhuma nesses modelos: ele vê tudo justamente por não ter. Somar com
OU o que não existe deixa a regra da praça sozinha, e ela passa a valer para
a pessoa inteira.

Foi o que aconteceu no prod: a gerente comercial se escalou numa feira e
passou a ver 2 transferências de 12.442, 1 evento de 10 e 1 caixa de 16. Não
conseguia abrir um acerto.

A regra de registro se avalia com o `user` na mão, então a pergunta é feita
aqui, por modelo: esta pessoa teria este direito SEM os papéis da praça? Se
teria, a regra da praça não a alcança. Se não teria, vale -- e é isso que
impede o caminho contrário: o editor que vai vender no lançamento do livro
dele vê o evento dele e o caixa dele, e não vira gerente de feiras por três
dias.

Os dois métodos são públicos porque o `domain_force` de `ir.rule` os chama,
como já chama `has_group`. Dizem só sim ou não sobre grupos.
"""
from odoo import api, models

PRACA = (
    'liber_fairs_pos.group_fair_cashier',
    'liber_fairs_pos.group_fair_field',
    'liber_fairs_pos.group_fair_crew',
)


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _fair_grupos_da_praca(self):
        grupos = self.env['res.groups']
        for xmlid in PRACA:
            grupos |= self.env.ref(xmlid, raise_if_not_found=False) \
                or self.env['res.groups']
        return grupos.sudo()

    def _fair_grupos_de_fora(self):
        """Tudo o que a pessoa tem sem contar os papéis da praça."""
        self.ensure_one()
        proprios = self.sudo().group_ids - self._fair_grupos_da_praca()
        return proprios | proprios.all_implied_ids

    @api.readonly
    def fair_has_outside_group(self, group_ext_id):
        """True se a pessoa tem este grupo por direito próprio.

        "Próprio" é o que sobra tirando atendente, supervisor e marca de
        equipe -- e o que eles implicam. O papel de PDV que veio com o de
        atendente não conta; o de quem opera o caixa da loja conta.
        """
        self.ensure_one()
        grupo = self.env.ref(group_ext_id, raise_if_not_found=False)
        return bool(grupo) and grupo in self._fair_grupos_de_fora()

    @api.readonly
    def fair_crew_only(self):
        """True quando todos os grupos da pessoa vêm dos perfis de praça.

        Vale com a feira aberta (o papel de atendente) e entre uma feira e
        outra (a marca de equipe, que o Retorno não tira). É a mesma pergunta
        que encolhe a home (`ir.ui.menu`): quem tem a home da praça é quem
        fica preso ao evento dele.
        """
        self.ensure_one()
        atendente = self.env.ref(
            'liber_fairs_pos.group_fair_cashier', raise_if_not_found=False)
        supervisor = self.env.ref(
            'liber_fairs_pos.group_fair_field', raise_if_not_found=False)
        marca = self.env.ref(
            'liber_fairs_pos.group_fair_crew', raise_if_not_found=False)
        if not atendente or not supervisor or not marca:
            return False
        grupos = set(self._get_group_ids())
        if atendente.id not in grupos and marca.id not in grupos:
            return False
        cabe = set((atendente | supervisor | marca).sudo().all_implied_ids.ids)
        cabe.update((marca | self.env.ref('base.group_user')).ids)
        # Recursos técnicos é chave de modo desenvolvedor, não papel.
        tecnico = self.env.ref('base.group_no_one', raise_if_not_found=False)
        if tecnico:
            cabe.add(tecnico.id)
        return grupos <= cabe
