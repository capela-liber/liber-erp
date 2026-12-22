# -*- coding: utf-8 -*-
"""A prateleira do fechamento é de UMA empresa.

O módulo sempre prometeu "um pacote por empresa e por mês", e o empacotamento
sempre cumpriu: toda consulta filtra por `company_id` na mão. O que não havia
era regra de registro, e sem ela a LISTA servia a qualquer um os fechamentos
de todas as empresas do grupo ; com os números no nome do registro e o ZIP a
um clique de distância.

O direito de contabilidade não resolve isso: `account.group_account_manager`
diz que a pessoa fecha mês, não diz de QUEM.
"""

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestCloseMultiCompany(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # As empresas são as do banco: `res.company.create` esbarra no
        # `fiscalyear_last_day` que o `account` exige, e o teste quebraria
        # por um motivo que não tem nada a ver com o que se prova aqui.
        companies = cls.env['res.company'].search([], order='id')
        cls.skip_reason = None
        if len(companies) < 2:
            cls.skip_reason = "needs two companies on the database"
            return
        cls.company_a, cls.company_b = companies[0], companies[1]

        cls.user_a = cls.env['res.users'].create({
            'name': "Fecha o mês da A",
            'login': 'close_only_a',
            'company_id': cls.company_a.id,
            'company_ids': [(6, 0, [cls.company_a.id])],
            'group_ids': [(4, cls.env.ref('account.group_account_manager').id)],
        })

        Close = cls.env['liber.accounting.close']
        cls.close_a = Close.create({
            'company_id': cls.company_a.id,
            'date_from': '2019-03-01',
            'date_to': '2019-03-31',
        })
        cls.close_b = Close.create({
            'company_id': cls.company_b.id,
            'date_from': '2019-03-01',
            'date_to': '2019-03-31',
        })
        cls.check_b = cls.env['liber.accounting.close.check'].create({
            'close_id': cls.close_b.id,
            'code': 'drafts',
            'name': "Rascunhos em aberto",
            'level': 'block',
            'count': 3,
        })
        cls.item_b = cls.env['liber.accounting.close.check.item'].create({
            'check_id': cls.check_b.id,
            'document': 'FAT/2019/0003',
            'detail': "Cliente da outra empresa",
        })

    def setUp(self):
        super().setUp()
        if self.skip_reason:
            self.skipTest(self.skip_reason)

    def _as_a(self, model):
        return self.env[model].with_user(self.user_a).with_company(self.company_a)

    def test_sees_its_own_package(self):
        """Caminho feliz: quem fecha a A continua enxergando o mês da A."""
        found = self._as_a('liber.accounting.close').search([])
        self.assertIn(self.close_a, found,
                      "a regra não pode esconder o fechamento da própria casa")

    def test_does_not_see_the_other_company(self):
        """O caso que motivou a regra: a lista trazia o mês da outra empresa."""
        found = self._as_a('liber.accounting.close').search([])
        self.assertNotIn(self.close_b, found,
                         "o fechamento da outra empresa não entra na lista")

    def test_children_do_not_leak_either(self):
        """A pendência e o item dela são da empresa do fechamento, não de quem lê.

        Sem regra nos filhos, um `search` no modelo da conferência contava os
        rascunhos da outra empresa mesmo com o pai escondido.
        """
        checks = self._as_a('liber.accounting.close.check').search([])
        self.assertNotIn(self.check_b, checks)
        items = self._as_a('liber.accounting.close.check.item').search([])
        self.assertNotIn(self.item_b, items)

    def test_reading_the_other_company_raises(self):
        """Caso de erro: pelo id, na mão, tem de bater na porta fechada."""
        with self.assertRaises(AccessError):
            self.close_b.with_user(self.user_a).with_company(
                self.company_a).read(['date_from'])
