# -*- coding: utf-8 -*-
"""O mundo mínimo de um fechamento: uma empresa com plano de contas e um mês.

A empresa é a do banco, nunca uma nova: `res.company.create` exige o
`fiscalyear_last_day` que o módulo de contabilidade impõe, e criar empresa
dentro do teste quebra por um motivo que não tem nada a ver com o que se está
provando.
"""

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class CloseCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.journal_sale = cls.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', cls.company.id)],
            limit=1)
        if not cls.journal_sale:
            # Banco sem plano de contas não prova nada sobre fechamento --
            # e sair aqui é mais honesto do que montar um plano de mentira.
            cls.skip_reason = "no chart of accounts on %s" % cls.company.name
        else:
            cls.skip_reason = None

        # Um mês antigo o bastante para que o que se conta na conferência
        # tenha nascido aqui, e não seja resto de outro teste ou de um seed.
        cls.date_from = fields.Date.to_date('2019-03-01')
        cls.date_to = fields.Date.to_date('2019-03-31')

        cls.customer = cls.env['res.partner'].create({'name': 'Cliente do Fechamento'})
        cls.vendor = cls.env['res.partner'].create({'name': 'Fornecedor do Fechamento'})
        cls.accountant = cls.env['res.partner'].create({
            'name': 'Escritório Contábil do Teste',
            'email': 'contador@escritorio.test',
            'company_type': 'company',
        })

    def setUp(self):
        super().setUp()
        if self.skip_reason:
            self.skipTest(self.skip_reason)

    def _close(self, **values):
        return self.env['liber.accounting.close'].create(dict({
            'company_id': self.company.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
        }, **values))

    def _invoice(self, move_type='out_invoice', post=True, date=None,
                 amount=100.0, nfe_key=False):
        partner = self.customer if move_type.startswith('out') else self.vendor
        invoice = self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': partner.id,
            'invoice_date': date or self.date_from,
            'date': date or self.date_from,
            'company_id': self.company.id,
            'invoice_line_ids': [(0, 0, {
                'name': 'Livro do Fechamento',
                'quantity': 1,
                'price_unit': amount,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        if nfe_key:
            invoice.nfe_key = nfe_key
        if post:
            invoice.action_post()
        return invoice

    @staticmethod
    def _key(tail):
        """Chave de NFe com os 44 dígitos que o constrains do liber_nfe_xml exige."""
        return str(tail).rjust(44, '0')

    def _next_month(self):
        first = fields.Date.context_today(self.env.user).replace(day=1)
        return first - relativedelta(months=1)
