# -*- coding: utf-8 -*-
"""O comprador do Olist que escreve ao Atendimento: pelo gateway de verdade."""
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.liber_olist_sac_support import post_init_hook

DOMINIO = 'ponte-sac.example.com'

EMAIL = """Return-Path: <{de}>
To: comercial-ponte@{dominio}
From: Cliente <{de}>
Subject: {assunto}
Message-ID: <{msgid}@cliente.example.com>
{extra}Date: Wed, 16 Dec 2026 10:00:00 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"

{corpo}
"""


@tagged('post_install', '-at_install')
class TestSacSupport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.dominio = cls.env['mail.alias.domain'].create({
            'name': DOMINIO, 'company_ids': [(4, company.id)]})
        company.alias_domain_id = cls.dominio
        cls.equipe = cls.env['liber.support.team'].create({
            'name': "Comercial Ponte", 'company_id': company.id,
            'alias_name': 'comercial-ponte'})
        cls.equipe.alias_id.alias_domain_id = cls.dominio
        cls.env['olist.account'].search([]).write({'active': False})
        cls.conta = cls.env['olist.account'].create({
            'name': "Olist Ponte", 'company_id': company.id,
            'token': "TOKEN-P", 'read_only': True, 'stock_reserve': 0})
        cls.Chamado = cls.env['liber.support.ticket']

    def _pedido(self, numero, email='ana@cliente.example.com',
                data='2026-12-10', situacao='Aprovado', loja=False):
        return self.env['olist.order'].create({
            'account_id': self.conta.id, 'olist_id': 'P-' + numero,
            'numero': numero, 'numero_ecommerce': loja,
            'situacao': situacao, 'valor': 80.0, 'data_pedido': data,
            'cliente_nome': "Ana", 'cliente_email': email,
            'detalhe_lido_em': '2026-12-10 12:00:00'})

    def _recebe(self, de, assunto, msgid, corpo="Olá", referencia=None):
        extra = "In-Reply-To: %s\nReferences: %s\n" % (
            referencia, referencia) if referencia else ""
        return self.env['mail.thread'].message_process(None, EMAIL.format(
            de=de, dominio=DOMINIO, assunto=assunto, msgid=msgid,
            corpo=corpo, extra=extra).encode())

    def _chamados(self):
        return self.Chamado.search([('team_id', '=', self.equipe.id)])

    # ------------------------------------------------------------------

    def test_comprador_cai_no_pedido_e_nao_abre_chamado(self):
        pedido = self._pedido('3001')
        self._recebe('ana@cliente.example.com', "Meu livro não chegou", 'p1',
                     corpo="Comprei faz uma semana.")
        self.assertFalse(self._chamados(), "comprador não abre chamado")
        self.assertIn("Comprei faz uma semana.",
                      " ".join(pedido.message_ids.mapped('body')))
        self.assertTrue(pedido.sac_pendente)

    def test_quem_nao_e_comprador_abre_chamado(self):
        self._pedido('3002')
        self._recebe('livraria@loja.example.com', "Pedido de reposição", 'p2')
        self.assertEqual(len(self._chamados()), 1)

    def test_endereco_da_casa_nunca_vai_para_pedido(self):
        """Compra de teste com o e-mail da casa não desvia a equipe."""
        self._pedido('3003', email='marketing@%s' % DOMINIO)
        self._recebe('marketing@%s' % DOMINIO, "Campanha de dezembro", 'p3')
        self.assertEqual(len(self._chamados()), 1)
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': "Jorge", 'login': 'ponte_jorge',
                'email': 'jorge@casa.example.com'})
        self._pedido('3004', email=usuario.email)
        self._recebe(usuario.email, "Encaminhando", 'p4')
        self.assertEqual(len(self._chamados()), 2)

    def test_compra_antiga_e_encerrada_abre_chamado(self):
        self._pedido('3005', email='velho@cliente.example.com',
                     data='2025-01-10', situacao='Entregue')
        self._recebe('velho@cliente.example.com', "Vocês têm o livro X?", 'p5')
        self.assertEqual(len(self._chamados()), 1)

    def test_numero_da_loja_desempata(self):
        primeiro = self._pedido('3006', email='bia@cliente.example.com',
                                data='2026-12-01', loja='2534')
        segundo = self._pedido('3007', email='bia@cliente.example.com',
                               data='2026-12-12', loja='2601')
        self._recebe('bia@cliente.example.com',
                     "Re: Atualização de envio do pedido #2534", 'p6')
        self.assertTrue(primeiro.sac_pendente, "o pedido citado no assunto")
        self.assertFalse(segundo.sac_pendente)

    def test_resposta_a_chamado_existente_fica_no_chamado(self):
        chamado = self.Chamado.create({
            'name': "Dúvida antiga", 'team_id': self.equipe.id,
            'email_from': 'ana@cliente.example.com'})
        chamado.message_post(body="Respondemos.", message_type='comment',
                             subtype_xmlid='mail.mt_comment')
        referencia = chamado.message_ids[:1].message_id
        pedido = self._pedido('3008')
        self._recebe('ana@cliente.example.com', "Re: Dúvida antiga", 'p7',
                     corpo="Obrigada!", referencia=referencia)
        self.assertIn("Obrigada!", " ".join(chamado.message_ids.mapped('body')))
        self.assertFalse(pedido.sac_pendente)

    def test_levar_ao_pedido_e_o_gancho_da_instalacao(self):
        pedido = self._pedido('3009')
        aberto = self.Chamado.create({
            'name': "Cadê meu pedido?", 'team_id': self.equipe.id,
            'email_from': 'Ana <ana@cliente.example.com>'})
        aberto.message_post(body="Cadê?", message_type='email',
                            author_id=self.env['res.partner'].create(
                                {'name': "Ana", 'email': 'ana@cliente.example.com'}).id,
                            subtype_xmlid='mail.mt_comment')
        fechado = self.Chamado.create({
            'name': "Assunto velho", 'team_id': self.equipe.id,
            'email_from': 'ana@cliente.example.com',
            'stage_id': self.env.ref('liber_support.stage_resolved').id})
        estranho = self.Chamado.create({
            'name': "Reposição", 'team_id': self.equipe.id,
            'email_from': 'livraria@loja.example.com'})
        self.assertEqual(aberto.olist_order_id, pedido)
        self.assertFalse(estranho.olist_order_id)

        post_init_hook(self.env)

        self.assertTrue(aberto.stage_id.is_closed, "o aberto fecha")
        self.assertIn("Cadê?", " ".join(pedido.message_ids.mapped('body')))
        self.assertTrue(pedido.sac_pendente, "a última palavra foi da cliente")
        self.assertEqual(fechado.stage_id,
                         self.env.ref('liber_support.stage_resolved'),
                         "o resolvido fica onde está")
        self.assertFalse(estranho.stage_id.is_closed)
        with self.assertRaises(UserError):
            estranho.action_levar_ao_pedido()
