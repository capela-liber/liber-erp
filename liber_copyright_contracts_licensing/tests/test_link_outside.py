# -*- coding: utf-8 -*-
"""Licenças feitas FORA do módulo (18/11/2026): o botão "Localizar" do
contrato acha as faturas de cliente soltas, e o assistente as vincula,
perguntando a obra de cada linha. A fatura emitida não muda de texto nem de
conta; ganha o contrato, a obra e o analítico do favorecido."""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .common import LicensingCommon


@tagged("post_install", "-at_install", "copyright_licensing")
class TestLinkOutsideLicences(LicensingCommon, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_licensing()
        cls.service = cls.env["product.product"].create({
            "name": "Cessão de direitos (avulsa)", "type": "service"})
        cls.manager = cls.env["res.users"].create({
            "name": "Gerente DA", "login": "gerente_vincula",
            "company_id": cls.company.id, "company_ids": [Command.set(cls.company.ids)],
            "group_ids": [Command.link(cls.env.ref("base.group_user").id),
                          Command.link(cls.env.ref("liber_copyright_contracts.group_contract_manager").id),
                          Command.link(cls.env.ref("account.group_account_invoice").id)],
        })
        cls.manager_no_invoicing = cls.env["res.users"].create({
            "name": "Gerente sem Faturamento", "login": "gerente_sem_fat",
            "group_ids": [Command.link(cls.env.ref("base.group_user").id),
                          Command.link(cls.env.ref("liber_copyright_contracts.group_contract_manager").id)],
        })
        cls.assistant = cls.env["res.users"].create({
            "name": "Assistente DA", "login": "assistente_vincula",
            "group_ids": [Command.link(cls.env.ref("base.group_user").id),
                          Command.link(cls.env.ref("liber_copyright_contracts.group_contract_user").id)],
        })

    def _outside_invoice(self, amount=1000.0, post=True, pay=True, product=None):
        """A licence the way it was made before the module: a plain customer
        invoice with a service, no contract, no analytic."""
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.licensee.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": (product or self.service).id,
                "name": "Cessão do poema A Triste Partida para antologia",
                "quantity": 1,
                "price_unit": amount,
                "tax_ids": [Command.clear()],
            })],
        })
        if post:
            move.action_post()
        if post and pay:
            self._pay(move)
        return move

    def _link(self, moves, user=None, work=None):
        user = user or self.manager
        action = moves.with_user(user).with_context(
            edlab_license_link_contract_id=self.contract.id
        ).action_edlab_open_license_link()
        wizard = self.env["edlab.license.link.wizard"].with_user(user).browse(action["res_id"])
        if work:
            wizard.line_ids.work_id = work
        return wizard, wizard.action_link()

    def test_locate_finds_the_loose_invoice_and_link_books_the_share(self):
        """Caminho feliz: a fatura paga aparece no Localizar, o vínculo põe
        contrato, obra e analítico, e a parte do autor (40%) entra na hora,
        sem mexer na descrição nem na conta da fatura emitida."""
        move = self._outside_invoice()
        line = move.invoice_line_ids
        name, account = line.name, line.account_id
        action = self.contract.with_user(self.manager).action_locate_license_invoices()
        found = self.env["account.move"].with_user(self.manager).search(action["domain"])
        self.assertIn(move, found)
        wizard, result = self._link(move)
        self.assertEqual(wizard.line_ids.work_id, self.book, "contrato de uma obra vem preenchido")
        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual(move.edlab_license_contract_id, self.contract)
        self.assertEqual(line.edlab_license_work_id, self.book)
        self.assertEqual(line.name, name)
        self.assertEqual(line.account_id, account)
        self.assertIn(str(self.account.id), line.analytic_distribution)
        entries = self._licence_entries()
        self.assertEqual(len(entries), 1)
        self.assertAlmostEqual(entries.amount, -400.0)
        self.assertEqual(self.contract.edlab_license_count, 1)
        # já vinculada, sai do Localizar
        self.assertNotIn(move, self.env["account.move"].search(action["domain"]))

    def test_unpaid_invoice_books_when_paid(self):
        """Edge: fatura ainda em aberto vincula sem parte do autor; quando é
        paga, o gancho de pagamento do módulo lança a parte."""
        move = self._outside_invoice(pay=False)
        self._link(move)
        self.assertFalse(self._licence_entries())
        self._pay(move)
        self.assertAlmostEqual(self._licence_entries().amount, -400.0)

    def test_book_sale_is_not_a_licence(self):
        """Edge: fatura que vende livro não aparece e, forçada, é recusada."""
        move = self._outside_invoice(product=self.book.product_variant_id)
        action = self.contract.with_user(self.manager).action_locate_license_invoices()
        self.assertNotIn(move, self.env["account.move"].search(action["domain"]))
        with self.assertRaises(UserError):
            self._link(move)
        self.assertFalse(move.edlab_license_contract_id)

    def test_several_works_ask_the_work(self):
        """Contrato com duas obras: a obra vem em branco e é obrigatória."""
        other = self.env["product.template"].create({"name": "Ispinho e fulô", "type": "consu"})
        self.contract.write({"royalty_line_ids": [Command.create({
            "partner_id": self.author.id, "product_id": other.id, "license_percentage": 20.0})]})
        self.contract.royalty_line_ids.filtered(
            lambda r: r.product_id == other).action_create_analytic_account()
        move = self._outside_invoice()
        action = move.with_user(self.manager).with_context(
            edlab_license_link_contract_id=self.contract.id).action_edlab_open_license_link()
        wizard = self.env["edlab.license.link.wizard"].browse(action["res_id"])
        self.assertFalse(wizard.line_ids.work_id)
        with self.assertRaises(UserError):
            wizard.with_user(self.manager).action_link()
        wizard.line_ids.work_id = other
        wizard.with_user(self.manager).action_link()
        self.assertEqual(move.invoice_line_ids.edlab_license_work_id, other)
        # a parte é a da linha da outra obra (20%), não a do livro 1
        self.assertFalse(self._licence_entries())
        other_royalty = self.contract.royalty_line_ids.filtered(lambda r: r.product_id == other)
        share = self.env["account.analytic.line"].sudo().search(
            [("edlab_license_royalty_line_id", "=", other_royalty.id)])
        self.assertAlmostEqual(share.amount, -200.0)

    def test_cog_entry_only_for_who_can_link(self):
        """A lista de licenças só acende a entrada da engrenagem para gerente
        com Faturamento; o contrato não tem mais botão na caixa."""
        ctx = lambda u: self.contract.with_user(u).action_view_license_invoices()["context"]
        self.assertTrue(ctx(self.manager)["edlab_license_can_locate"])
        self.assertFalse(ctx(self.manager_no_invoicing)["edlab_license_can_locate"])
        self.assertFalse(ctx(self.assistant)["edlab_license_can_locate"])
        view = self.env.ref("liber_copyright_contracts_licensing.view_edlab_contract_form_licensing")
        self.assertNotIn("action_locate_license_invoices", view.arch_db)

    def test_who_can_link(self):
        """Erro: assistente não vincula; gerente sem Faturamento ouve por quê."""
        move = self._outside_invoice()
        with self.assertRaises(AccessError):
            self.contract.with_user(self.assistant).action_locate_license_invoices()
        with self.assertRaises(UserError):
            self.contract.with_user(self.manager_no_invoicing).action_locate_license_invoices()
        with self.assertRaises(AccessError):
            self.contract.with_user(self.assistant)._edlab_link_licence_lines(
                {move.invoice_line_ids: self.book})
        self.assertFalse(move.edlab_license_contract_id)

    def test_invoice_of_another_contract_is_refused(self):
        other_contract = self.env["edlab.contract"].create({
            "signature_date": fields.Date.today() - timedelta(days=10),
            "royalty_line_ids": [Command.create({
                "partner_id": self.author.id, "product_id": self.book.id})]})
        move = self._outside_invoice()
        move.edlab_license_contract_id = other_contract
        with self.assertRaises(UserError):
            self.contract.with_user(self.manager)._edlab_link_licence_lines(
                {move.invoice_line_ids: self.book})
