# -*- coding: utf-8 -*-
"""O tour do assistente financeiro emitindo a NFS-e, pela tela de verdade.

O ORM prova o ciclo; este prova que o PERFIL chega lá: abre a fatura, vê a aba,
clica Emitir e Consultar (o formulário lê campos que o direito precisa cobrir).
A Focus é falsa -- nada sai para a rede.
"""
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from ..models.res_company import ResCompany
from .test_account_move_nfse import FakeNfseClient

LOGIN = 'nfse_tour'


@tagged('post_install', '-at_install', 'focus_nfse', 'focus_nfse_tour')
class TestNfseTour(HttpCase):

    def test_fatura_de_livro_digital_oferece_nfe_e_nao_nfse(self):
        """A fatura de ebooks na tela: Emitir NFe sim, Emitir NFS-e não."""
        grupo = self.env.ref('liber_roles.group_financeiro_assistente',
                             raise_if_not_found=False)
        if not grupo:
            self.skipTest("liber_roles não instalado: sem o perfil a provar")
        if 'metabooks_product_type' not in self.env['product.template']._fields:
            self.skipTest("liber_metabooks_integration não instalado")
        company = self.env.company
        login = LOGIN + '_digital'
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Financeiro do Tour Digital', 'login': login,
            'password': login, 'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, grupo.id)],
        })
        cliente = self.env['res.partner'].create({
            'name': 'Distribuidora Digital do Tour', 'is_company': True})
        BookType = self.env['metabooks.book.type']
        ebook = (BookType.search([('name', '=', 'ebook')], limit=1)
                 or BookType.create({'name': 'ebook'}))
        ficha = self.env['product.template'].create({
            'name': 'Ebook do Tour', 'type': 'consu', 'list_price': 30.0,
            'metabooks_product_type': ebook.id})
        self.assertEqual(ficha.type, 'service')
        livro = ficha.product_variant_id
        diario = self.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
        fatura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cliente.id,
            'journal_id': diario.id, 'invoice_date': '2026-11-18',
            'invoice_line_ids': [(0, 0, {
                'product_id': livro.id, 'name': livro.name, 'quantity': 1,
                'price_unit': 30.0, 'tax_ids': [(5, 0, 0)]})],
        })
        fatura.action_post()
        self.assertFalse(fatura.nfse_eh_servico)
        self.start_tour(
            '/odoo/action-account.action_move_out_invoice_type/%s' % fatura.id,
            'nfse_livro_digital_tour', login=login)

    def test_nfse_emitir_tour(self):
        grupo = self.env.ref('liber_roles.group_financeiro_assistente',
                             raise_if_not_found=False)
        if not grupo:
            self.skipTest("liber_roles não instalado: sem o perfil a provar")
        company = self.env.company
        sp = self.env.ref('base.state_br_sp')
        company.write({
            'vat': '24768188000180', 'focus_ambiente': 'homologacao',
            'focus_token_homologacao': 'tok-tour',
            'nfse_inscricao_municipal': '54731615',
            'nfse_codigo_municipio': '3550308',
            'nfse_item_lista_servico': '3158', 'nfse_aliquota': 5.0,
            'nfse_ibs_cbs_classificacao': '000001',
            'nfse_codigo_nbs': '114031000',
            'nfse_codigo_indicador_operacao': '100301',
        })
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Financeiro do Tour', 'login': LOGIN, 'password': LOGIN,
            'lang': 'en_US', 'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, grupo.id)],
        })
        cliente = self.env['res.partner'].create({
            'name': 'Tomador do Tour', 'is_company': True,
            'vat': '16.509.486/0001-28', 'street': 'Rua Milton Ribeiro',
            'nfe_numero': '61', 'nfe_bairro': 'Vila Guilherme',
            'city': 'São Paulo', 'state_id': sp.id, 'zip': '02055-060',
            'country_id': self.env.ref('base.br').id,
        })
        servico = self.env['product.product'].create({
            'name': 'Revisão do Tour', 'type': 'service', 'list_price': 800.0})
        diario = self.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
        fatura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cliente.id,
            'journal_id': diario.id, 'invoice_date': '2026-11-13',
            'invoice_line_ids': [(0, 0, {
                'product_id': servico.id, 'name': servico.name, 'quantity': 1,
                'price_unit': 800.0, 'tax_ids': [(5, 0, 0)]})],
        })
        fatura.action_post()

        fake = FakeNfseClient()
        with patch.object(ResCompany, '_nfse_client', lambda self_: fake):
            self.start_tour(
                '/odoo/action-account.action_move_out_invoice_type/%s' % fatura.id,
                'nfse_emitir_tour', login=LOGIN)
        self.assertEqual(len(fake.emissoes), 1)
        fatura.invalidate_recordset()
        self.assertEqual(fatura.nfse_status, 'autorizado')
