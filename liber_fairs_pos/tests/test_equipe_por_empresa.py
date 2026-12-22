# -*- coding: utf-8 -*-
"""A equipe da feira segue o seletor de empresas, como a feira.

Mesma família do defeito das Perdas (27/11/2026): sem regra de empresa, a
equipe de uma feira de uma empresa aparecia com só outra ativada, e o nome da
feira em cada linha dava Erro de acesso.
"""
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_fairs_pos')
class TestEquipePorEmpresa(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # res.company.create quebra nos bancos da casa: usam-se as que há.
        empresas = cls.env['res.company'].search([], order='id', limit=2)
        if len(empresas) < 2:
            cls.skipTest(cls, "o banco precisa de duas empresas")
        cls.empresa_a, cls.empresa_b = empresas
        # Contato sem usuário: a equipe não dá acesso a ninguém aqui.
        cls.operador = cls.env['res.partner'].create({'name': 'Operadora de teste'})
        cls.equipes = {}
        for empresa in (cls.empresa_a, cls.empresa_b):
            feira = cls.env['event.fair'].with_company(empresa).create({
                'name': 'Feira da equipe %s' % empresa.id,
                'date_start': date(2026, 11, 25),
                'date_end': date(2026, 11, 29),
                'company_id': empresa.id})
            cls.equipes[empresa] = cls.env['event.fair.cashier'].create({
                'fair_id': feira.id, 'partner_id': cls.operador.id})
        cls.usuario = cls.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': 'Equipe nas duas empresas',
                'login': 'equipe_duas_empresas',
                'company_id': cls.empresa_a.id,
                'company_ids': [(6, 0, [cls.empresa_a.id, cls.empresa_b.id])],
                'group_ids': [(4, cls.env.ref('base.group_user').id),
                              (4, cls.env.ref('liber_fairs.group_fair_user').id)],
            })

    def _equipe(self, *empresas):
        return self.env['event.fair.cashier'].with_user(self.usuario).with_context(
            allowed_company_ids=[e.id for e in empresas])

    def test_as_duas_empresas_ativas_mostram_as_duas_equipes(self):
        achadas = self._equipe(self.empresa_a, self.empresa_b).search(
            [('partner_id', '=', self.operador.id)])
        self.assertEqual(
            achadas, self.equipes[self.empresa_a] | self.equipes[self.empresa_b])

    def test_so_uma_empresa_ativa_lista_so_a_equipe_dela(self):
        achadas = self._equipe(self.empresa_a).search(
            [('partner_id', '=', self.operador.id)])
        self.assertEqual(achadas, self.equipes[self.empresa_a])
        dados = achadas.read(['fair_id'])
        self.assertEqual(dados[0]['fair_id'][0],
                         self.equipes[self.empresa_a].fair_id.id)

    def test_equipe_da_outra_empresa_nao_se_abre_com_ela_desativada(self):
        equipe_b = self._equipe(self.empresa_a).browse(
            self.equipes[self.empresa_b].id)
        with self.assertRaises(AccessError):
            equipe_b.read(['name'])
