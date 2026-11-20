# -*- coding: utf-8 -*-
"""A HOME DE QUEM SÓ TRABALHA A FEIRA (14/11/2026).

A equipe do evento entra como usuário interno, e o usuário interno do Odoo
abre uma dúzia de aplicativos sem grupo nenhum -- Contatos, Painéis, Lista de
tarefas, Funcionários, Despesas, Metabooks... O supervisor e a atendente
chegavam à home e achavam catorze ícones para usar dois.

Pôr grupo nesses menus não serve: menu sem grupo é ABERTO, e o primeiro grupo
que ganha o FECHA para todo o resto da casa. Menu no Odoo é lista de
permitidos, não há "negar". Então o recorte se faz aqui, na pergunta "quais
menus esta pessoa vê", e só para quem é exclusivamente equipe de feira: todos
os grupos da pessoa cabem no que os perfis de praça já implicam. Quem da casa
tem qualquer outro papel e foi escalado num evento continua com a home dele.

Isto é a porta da frente, não a tranca. O que a equipe pode ler e gravar
continua decidido pelo ACL e pelas regras de `fair_staff.xml`.
"""
from odoo import api, models

# Os aplicativos de quem está na praça. O que não existir no banco é ignorado.
APPS_DA_PRACA = (
    'liber_fairs.menu_fairs_root',            # Eventos: a carga e o dia
    'point_of_sale.menu_point_root',          # Ponto de Venda: o balcão
    'document_knowledge.menu_document_root',  # Manual: o que cada um precisa saber
    'liber_training.menu_training_root',      # Treinamento: os cursos de feira
    'capela_training.menu_training_root',     # Cursos (o da casa, se houver)
    'mail.menu_root_discuss',                 # Mensagens: falar com a casa
)

# ENTRE UMA FEIRA E OUTRA (15/11/2026): sem evento aberto, a equipe não tem
# carga nem caixa. Fica o que serve para se preparar e conversar.
APPS_FORA_DE_FEIRA = (
    'document_knowledge.menu_document_root',
    'liber_training.menu_training_root',
    'capela_training.menu_training_root',
    'mail.menu_root_discuss',
)


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _so_equipe_de_feira(self):
        """True quando todos os grupos da pessoa vêm dos perfis de praça.

        Vale com a feira aberta (o papel de atendente) e entre uma feira e
        outra (a marca de equipe, que o Retorno não tira).
        """
        atendente = self.env.ref(
            'liber_fairs_pos.group_fair_cashier', raise_if_not_found=False)
        supervisor = self.env.ref(
            'liber_fairs_pos.group_fair_field', raise_if_not_found=False)
        marca = self.env.ref(
            'liber_fairs_pos.group_fair_crew', raise_if_not_found=False)
        if not atendente or not supervisor or not marca:
            return False
        grupos = set(self.env.user._get_group_ids())
        if atendente.id not in grupos and marca.id not in grupos:
            return False
        cabe = set((atendente | supervisor | marca).sudo().all_implied_ids.ids)
        cabe.update((marca | self.env.ref('base.group_user')).ids)
        # Recursos técnicos é chave de modo desenvolvedor, não papel.
        tecnico = self.env.ref('base.group_no_one', raise_if_not_found=False)
        if tecnico:
            cabe.add(tecnico.id)
        return grupos <= cabe

    def _visible_menu_ids(self, debug=False):
        # Sem cache próprio: o do núcleo já guarda o `super()`, e o
        # `load_menus` guarda o resultado daqui por usuário.
        visiveis = super()._visible_menu_ids(debug)
        if not self._so_equipe_de_feira():
            return visiveis
        # A ATENDENTE NÃO VÊ O EVENTOS (14/11/2026, pedido do dono: "a
        # atendente nem deveria ver o ícone Eventos, somente o Ponto de
        # Venda"). A conferência da carga, que era a única coisa dela ali,
        # passa a ser do supervisor.
        apps = APPS_DA_PRACA
        if not self.env.user.has_group('liber_fairs_pos.group_fair_cashier'):
            apps = APPS_FORA_DE_FEIRA
        elif not self.env.user.has_group('liber_fairs_pos.group_fair_field'):
            apps = tuple(a for a in apps if a != 'liber_fairs.menu_fairs_root')
        raizes = set()
        for xmlid in apps:
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu:
                raizes.add(menu.id)
        menus = self.sudo().browse(visiveis)
        return frozenset(
            m.id for m in menus
            if int(m.parent_path.split('/')[0]) in raizes)
