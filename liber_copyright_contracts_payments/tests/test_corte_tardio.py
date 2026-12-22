# -*- coding: utf-8 -*-
"""A venda que chega depois do acerto.

Um acerto (conta de 30/11, paga em 08/12) carimbou o corte no dia do
PAGAMENTO, e o lançamento "Pagamento" do corte zera tudo o que tem data até
ele. Vendas pagas (ou conciliadas) depois do último "Preencher linhas" entravam
com a data da fatura, caíam sob o corte e sumiam sem nunca terem sido pagas.

Contas feitas à mão (convenção da família): 10% sobre o líquido.
10 x R$ 10,00 = R$ 100,00 -> R$ 10,00;  5 x R$ 10,00 = R$ 50,00 -> R$ 5,00.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "copyright_payments")
class TestCorteTardio(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.author = cls.env["res.partner"].create({"name": "Autor Teste"})
        cls.customer = cls.env["res.partner"].create({"name": "Livraria Tardia"})
        cls.book = cls.env["product.template"].create({
            "name": "Crônicas de Teste", "type": "consu", "list_price": 10.0})
        cls.contract = cls.env["edlab.contract"].create({
            "signature_date": today - timedelta(days=60),
            "expiration_date": today + timedelta(days=365),
            "royalty_line_ids": [(0, 0, {
                "partner_id": cls.author.id,
                "product_id": cls.book.id,
                "tier_ids": [(0, 0, {"qty_from": 0, "qty_to": 0,
                                     "percentage": 10.0})],
            })],
        })
        cls.line = cls.contract.royalty_line_ids
        cls.line.action_create_analytic_account()

    # ------------------------------------------------------------------
    def _sale(self, qty, days_ago=0):
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "invoice_date": fields.Date.today() - timedelta(days=days_ago),
            "invoice_line_ids": [(0, 0, {
                "product_id": self.book.product_variant_id.id,
                "quantity": qty,
                "price_unit": 10.0,
            })],
        })
        move.action_post()
        return move

    def _book(self, move):
        self.line._book_royalties_from_invoices(move)

    def _bill(self):
        self.contract.action_generate_royalty_bills()
        return self.env["account.move"].search([
            ("edlab_contract_id", "=", self.contract.id),
            ("move_type", "=", "in_invoice"),
        ], order="id desc", limit=1)

    def _pay(self, bill):
        bill.invoice_payment_term_id = False
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill.ids,
        ).create({})._create_payments()
        self.env.cr.flush()  # o acerto roda no precommit

    def _balance(self):
        """Saldo da conta analítica: negativo = devido ao autor."""
        return sum(self.env["account.analytic.line"].sudo().search([
            ("account_id", "=", self.line.analytic_account_id.id),
        ]).mapped("amount"))

    # ------------------------------------------------------------------
    def test_venda_paga_depois_do_acerto_vai_para_o_proximo(self):
        """Caminho feliz: o acerto paga R$ 10,00; uma venda datada ANTES do
        corte, lançada só depois dele, fica devida (R$ 5,00) em vez de ser
        engolida pelo "Pagamento"."""
        self._book(self._sale(10, days_ago=10))
        self._pay(self._bill())
        cutoff = self.line.last_payment_date
        self.assertEqual(cutoff, fields.Date.today())
        self.assertAlmostEqual(self._balance(), 0.0, places=2)

        late = self._sale(5, days_ago=5)  # data anterior ao corte
        self._book(late)
        accrual = self.env["account.analytic.line"].sudo().search([
            ("edlab_source_move_line_id.move_id", "=", late.id)])
        self.assertEqual(accrual.date, cutoff + timedelta(days=1),
                         "a venda tardia entra no dia seguinte ao corte")
        self.assertAlmostEqual(self._balance(), -5.0, places=2,
                               msg="R$ 5,00 devidos, não engolidos")
        # Rodar de novo não muda nada (idempotência + corte estável).
        self._book(late)
        self.assertAlmostEqual(self._balance(), -5.0, places=2)
        self.assertAlmostEqual(self.line._edlab_open_balance(), 5.0, places=2)

    def test_corte_e_o_dia_em_que_a_conta_foi_gerada(self):
        """A conta lê o saldo no dia em que é gerada. Venda lançada entre a
        geração e o pagamento não estava nela e tem de continuar devida."""
        self._book(self._sale(10, days_ago=10))
        bill = self._bill()
        generated = fields.Date.today() - timedelta(days=3)
        self.env.cr.execute(
            "UPDATE account_move SET create_date = %s WHERE id = %s",
            (fields.Datetime.now() - timedelta(days=3), bill.id))
        bill.invalidate_recordset(["create_date"])
        self._book(self._sale(5, days_ago=1))  # depois da geração
        self._pay(bill)
        self.assertEqual(self.line.last_payment_date, generated,
                         "o corte é o dia da geração, não o do pagamento")
        self.assertAlmostEqual(self._balance(), -5.0, places=2,
                               msg="a venda posterior à conta segue devida")

    def test_corte_importado_continua_quitando(self):
        """Caso de borda: corte sem conta de DA no sistema (migrado ou digitado
        para pagamentos feitos fora). Ele continua quitando tudo até a data,
        como antes -- é o recado de quem o gravou."""
        self.line.sudo().last_payment_date = fields.Date.today() - timedelta(days=2)
        self._book(self._sale(10, days_ago=5))
        self.assertFalse(self.line._edlab_cutoff_is_settlement())
        self.assertAlmostEqual(self._balance(), 0.0, places=2,
                               msg="venda anterior ao corte importado = quitada")
