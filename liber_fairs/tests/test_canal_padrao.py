# -*- coding: utf-8 -*-
"""O canal de vendas com que a feira nasce.

Uma regra: a casa escolhe o canal dos eventos UMA vez, em Definições, e toda
feira nova começa nele. Sem a escolha, vale a busca pelo nome -- que não sabe
desempatar entre "Feiras online" e "Feiras físicas", e foi por ela que a
Feira da USP de 2026 nasceu no canal errado.
"""
from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_fairs')
class TestCanalPadrao(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        Canal = cls.env['crm.team']
        # A ordem é a do defeito: o canal da internet vem ANTES na lista.
        cls.online = Canal.create({'name': 'Feiras online', 'sequence': 1})
        cls.fisicas = Canal.create({'name': 'Feiras físicas', 'sequence': 99})
        # Só os dois acima têm "feira" no nome: canal de outro teste ou do
        # banco não pode decidir o resultado.
        Canal.search([
            ('id', 'not in', (cls.online | cls.fisicas).ids),
            '|', ('name', 'ilike', 'feira'), ('name', 'ilike', 'event'),
        ]).write({'active': False})

    def _feira(self, **vals):
        return self.env['event.fair'].create(dict({
            'name': 'Feira do Canal Padrão',
            'date_start': date(2026, 12, 5),
            'date_end': date(2026, 12, 6),
            'company_id': self.company.id,
        }, **vals))

    def test_a_feira_nasce_no_canal_das_definicoes(self):
        """Caminho feliz: o que a casa escolheu vence a busca pelo nome."""
        self.company.fair_team_id = self.fisicas
        self.assertEqual(self._feira().team_id, self.fisicas)

    def test_a_definicao_grava_na_empresa(self):
        """A tela de Definições escreve no campo da empresa, e não noutro."""
        self.env['res.config.settings'].create(
            {'fair_team_id': self.fisicas.id}).execute()
        self.assertEqual(self.company.fair_team_id, self.fisicas)

    def test_sem_definicao_vale_a_busca_pelo_nome(self):
        """Edge: empresa que não escolheu continua como era."""
        self.company.fair_team_id = False
        self.assertEqual(self._feira().team_id, self.online)

    def test_canal_arquivado_nao_e_padrao(self):
        """Erro que não pode acontecer: feira nova num canal que saiu de uso."""
        self.company.fair_team_id = self.fisicas
        self.fisicas.active = False
        self.assertEqual(self._feira().team_id, self.online)

    def test_cada_feira_pode_trocar_o_canal(self):
        """O padrão é ponto de partida, não trava."""
        self.company.fair_team_id = self.fisicas
        self.assertEqual(
            self._feira(team_id=self.online.id).team_id, self.online)
