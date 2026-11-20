# -*- coding: utf-8 -*-
"""Compra de autor decidida pelo PAGAMENTO (18/11/2026): a fatura do
comercial é comum, com o desconto que ele digitar; paga pelo diário "Pago
com direito autoral", vira compra de autor e é abatida na próxima fatura de
DA. Sem caixa para marcar, sem desconto automático."""
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged

from .common import AuthorPurchaseCommon


@tagged("post_install", "-at_install", "copyright_author_purchase")
class TestAuthorPurchaseByPayment(AuthorPurchaseCommon, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_author()

    def test_paying_with_royalties_makes_it_an_author_purchase(self):
        """Caminho feliz: fatura comum, com o desconto digitado, paga pelo
        diário de DA -- marcada, valor na compensação, abatido na fatura."""
        self._accrue_royalties()
        invoice = self._invoice(self.author, [(self.own_book, 2)], discount=50.0)
        self.assertFalse(invoice.edlab_author_purchase)
        self._pay(invoice, journal=self.journal)
        self.assertTrue(invoice.edlab_author_purchase)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertAlmostEqual(self.author._edlab_purchase_pending(self.company), 100.0)
        offset = self._bill().invoice_line_ids.filtered("edlab_purchase_offset")
        self.assertAlmostEqual(offset.price_subtotal, -100.0)

    def test_author_gets_the_list_discount_by_default_on_screen(self):
        """Caminho feliz da tela: escolhido o autor, as linhas recebem o
        desconto da lista Autores (50% obra dele, 30% resto), sem caixa
        nenhuma; desconto digitado à mão fica; trocar para quem não é autor
        tira o padrão."""
        form = Form(self.env["account.move"].with_context(default_move_type="out_invoice"))
        form.partner_id = self.author
        with form.invoice_line_ids.new() as line:
            line.product_id = self.own_book.product_variant_id
        with form.invoice_line_ids.new() as line:
            line.product_id = self.other_book.product_variant_id
        with form.invoice_line_ids.new() as line:
            line.product_id = self.other_book.product_variant_id
            line.discount = 40.0
        move = form.save()
        discounts = sorted(move.invoice_line_ids.mapped("discount"))
        self.assertEqual(discounts, [30.0, 40.0, 50.0])
        form = Form(move)
        form.partner_id = self.stranger
        move = form.save()
        self.assertEqual(sorted(move.invoice_line_ids.mapped("discount")), [0.0, 0.0, 40.0])

    def test_integration_invoice_keeps_what_was_charged(self):
        """Edge: fatura criada por integração (sem tela) não ganha desconto
        depois -- ela traz o que foi cobrado."""
        invoice = self._invoice(self.author, [(self.own_book, 1)], post=False)
        self.assertEqual(invoice.invoice_line_ids.discount, 0.0)
        self.assertAlmostEqual(invoice.amount_total, 100.0)

    def test_paid_otherwise_is_not_an_author_purchase(self):
        """Edge: o autor que paga em dinheiro não tem compra a abater."""
        invoice = self._invoice(self.author, [(self.own_book, 1)])
        self._pay(invoice)
        self.assertFalse(invoice.edlab_author_purchase)
        self.assertAlmostEqual(self.author._edlab_purchase_pending(self.company), 0.0)

    def test_someone_without_contract_cannot_pay_with_royalties(self):
        """Erro: quem não é favorecido vigente não paga com DA, e a fatura
        não fica marcada."""
        invoice = self._invoice(self.stranger, [(self.own_book, 1)])
        with self.assertRaises(UserError):
            self._pay(invoice, journal=self.journal)
        self.assertFalse(invoice.edlab_author_purchase)
        self.assertEqual(invoice.payment_state, "not_paid")

    def test_statement_says_what_is_carried_to_the_next(self):
        """Compra maior que o líquido: o resumo abate até o líquido e diz o
        que fica para as próximas (o Fábio do staging: R$ 7,94 a receber,
        R$ 490,61 de compras)."""
        self._accrue_royalties(1)  # R$ 10 de DA
        invoice = self._invoice(self.author, [(self.own_book, 2)], discount=50.0)
        self._pay(invoice, journal=self.journal)
        st = self.author._edlab_royalty_statement()
        self.assertAlmostEqual(st["book_purchases_offset"], st["net"], places=2)
        self.assertAlmostEqual(st["net_after_purchases"], 0.0, places=2)
        self.assertAlmostEqual(st["book_purchases_carried"], 100.0 - st["net"], places=2)
        self.assertGreater(st["book_purchases_carried"], 0.0)
