# -*- coding: utf-8 -*-
"""O pacote: o ZIP, as planilhas inteiras, e a prova do que foi enviado."""

import base64
import io
import zipfile

import openpyxl

from odoo.addons.mail.tests.common import MailCommon
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CloseCase


def _sheet(package_bytes, filename):
    """Abre uma das planilhas de dentro do ZIP."""
    with zipfile.ZipFile(io.BytesIO(package_bytes)) as archive:
        data = archive.read(filename)
    return openpyxl.load_workbook(io.BytesIO(data), data_only=True).worksheets[0]


def _data_rows(sheet):
    """As linhas de dado: sem o cabeçalho e sem a linha de Total."""
    rows = [row for row in sheet.iter_rows(min_row=2, values_only=True)
            if any(cell not in (None, '') for cell in row)]
    return [row for row in rows if str(row[0] or '').strip().lower() not in
            ('total', 'totais')]


@tagged('post_install', '-at_install')
class TestPackage(CloseCase):

    def test_package_has_the_four_spreadsheets(self):
        """Caminho feliz: o ZIP sai com as quatro folhas dentro."""
        self._invoice(nfe_key=self._key(1))
        close = self._close()
        close.action_build_package()

        self.assertTrue(close.package, "o pacote tem de ter conteúdo")
        self.assertTrue(close.package_name.endswith('.zip'))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(close.package))) as zf:
            names = zf.namelist()
        for expected in ('00_CONFERENCIA.xlsx', '01_RECEBIMENTOS.xlsx',
                         '02_CONTAS-A-PAGAR.xlsx', '03_FATURAMENTO.xlsx'):
            self.assertIn(expected, names)

    def test_the_month_is_not_cut_at_eighty(self):
        """O defeito que este módulo existe para consertar.

        Exportar a lista pela tela entrega a PÁGINA carregada -- oitenta
        registros -- e a planilha que chega parece inteira. Oitenta e cinco
        notas têm de virar oitenta e cinco linhas.
        """
        moves = self.env['account.move'].create([{
            'move_type': 'out_invoice',
            'partner_id': self.customer.id,
            'invoice_date': self.date_from,
            'date': self.date_from,
            'company_id': self.company.id,
            'invoice_line_ids': [(0, 0, {
                'name': 'Livro %s' % number, 'quantity': 1,
                'price_unit': 10.0, 'tax_ids': [(5, 0, 0)]})],
        } for number in range(85)])
        moves.action_post()

        close = self._close()
        close.action_build_package()
        sheet = _sheet(base64.b64decode(close.package), '03_FATURAMENTO.xlsx')

        self.assertEqual(len(_data_rows(sheet)), 85,
                         "a planilha tem de trazer o mês inteiro, não a "
                         "primeira página dele")

    def test_cancelled_shows_but_does_not_count(self):
        """Borda: a cancelada viaja como documento e fica fora do total."""
        self._invoice(amount=100.0)
        cancelled = self._invoice(amount=999.0)
        cancelled.button_cancel()

        close = self._close()
        close.action_build_package()
        sheet = _sheet(base64.b64decode(close.package), '03_FATURAMENTO.xlsx')
        rows = _data_rows(sheet)

        amounts = [row[7] for row in rows]
        self.assertIn(999.0, amounts, "a cancelada aparece na folha")
        total_row = [row for row in sheet.iter_rows(min_row=2, values_only=True)
                     if str(row[0] or '').strip().lower() == 'total']
        self.assertTrue(total_row, "a folha tem linha de total")
        self.assertNotIn(999.0, [total_row[0][7]],
                         "a cancelada não entra no total")

    def test_summary_carries_the_figures(self):
        """O corpo do e-mail é o conhecimento de embarque: tem de ter números."""
        self._invoice(amount=250.0)
        close = self._close()
        close.action_build_package()

        self.assertTrue(close.summary)
        self.assertIn('250', close.summary.replace('.', '').replace(',', ''))

    def test_send_without_accountant_is_refused(self):
        """Caso de erro: sem contador escolhido, não há para quem enviar."""
        self.company.accountant_id = False
        self._invoice()
        close = self._close()
        close.action_build_package()

        with self.assertRaises(UserError):
            close.action_send()

    def test_send_to_a_contact_without_email_is_refused(self):
        """Caso de erro: contato escolhido, mas sem endereço na ficha.

        É o erro fácil desta configuração, e ele não pode aparecer só na hora
        do envio como um traceback -- tem de dizer QUAL contato e o que fazer.
        """
        mudo = self.env['res.partner'].create({'name': 'Contador Sem E-mail'})
        self.company.accountant_id = mudo
        self._invoice()
        close = self._close()
        close.action_build_package()

        with self.assertRaises(UserError):
            close.action_send()

    def test_new_version_only_after_sending(self):
        """Caso de erro: versão 2 de um pacote que nunca saiu não quer dizer nada."""
        close = self._close()
        with self.assertRaises(UserError):
            close.action_new_version()


@tagged('post_install', '-at_install')
class TestSending(MailCommon, CloseCase):
    """O envio e a prova, com o SMTP fora do caminho.

    O que se mocka aqui é a saída de rede, nunca o ORM: o e-mail tem de ser
    montado pelo Odoo de verdade para que o teste prove o anexo e o carimbo.
    """

    def test_sending_stamps_who_and_when(self):
        self.company.accountant_id = self.accountant
        self._invoice()
        close = self._close()
        close.action_build_package()

        with self.mock_mail_gateway():
            close.action_send()

        self.assertEqual(close.state, 'sent')
        # Os dois lados da prova: QUEM recebeu, e para onde foi de fato.
        self.assertEqual(close.sent_to_id, self.accountant)
        self.assertEqual(close.sent_to, 'contador@escritorio.test')
        self.assertEqual(close.sent_by_id, self.env.user)
        self.assertTrue(close.sent_on)

    def test_sent_package_travels_as_attachment(self):
        self.company.accountant_id = self.accountant
        self._invoice()
        close = self._close()
        close.action_build_package()

        with self.mock_mail_gateway():
            close.action_send()

        attachment = self.env['ir.attachment'].search(
            [('res_model', '=', close._name), ('res_id', '=', close.id)])
        self.assertTrue(attachment, "o ZIP tem de ir anexado")
        self.assertIn('.zip', attachment[0].name)

    def test_new_version_reopens_and_drops_the_old_package(self):
        """Borda: pacote corrigido é versão 2, e a antiga não fica pendurada."""
        self.company.accountant_id = self.accountant
        self._invoice()
        close = self._close()
        close.action_build_package()
        with self.mock_mail_gateway():
            close.action_send()

        close.action_new_version()

        self.assertEqual(close.version, 2)
        self.assertEqual(close.state, 'draft')
        self.assertFalse(close.package)

    def test_summary_split_survives_translation(self):
        """O resumo tem de somar o mesmo em qualquer idioma.

        A primeira versão comparava o rótulo TRADUZIDO da natureza: em inglês
        somava e em português dava zero, calada, porque dentro de um gerador o
        `_()` não encontra o idioma e cai no padrão.
        """
        invoice = self._invoice(amount=300.0)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids
        ).create({'payment_date': self.date_from})._create_payments()

        close = self._close()
        rows = close._receipt_rows()
        settled = sum(r['amount'] for r in rows if r['kind_key'] == 'invoice')

        in_portuguese = close.with_context(lang='pt_BR')._receipt_rows()
        settled_pt = sum(r['amount'] for r in in_portuguese
                         if r['kind_key'] == 'invoice')

        self.assertEqual(settled, settled_pt,
                         "a soma não pode depender do idioma")


    def test_every_revenue_row_is_identifiable(self):
        """Toda linha tem por onde ser pega, com nota fiscal ou sem.

        A equipe perguntou por que havia tanto "documento sem número": a NF é
        o número FISCAL e só existe quando a nota está ligada à fatura. O
        número do LANÇAMENTO existe sempre, e é ele que permite achar a linha
        no sistema quando o elo com o XML não foi gravado.
        """
        sem_nota = self._invoice(amount=77.0)

        close = self._close()
        close.action_build_package()
        sheet = _sheet(base64.b64decode(close.package), '03_FATURAMENTO.xlsx')
        rows = _data_rows(sheet)

        documentos = [row[2] for row in rows]
        self.assertIn(sem_nota.name, documentos,
                      "o número do lançamento tem de estar na folha")
        self.assertTrue(all(documentos),
                        "nenhuma linha pode ficar sem identificação")

    def test_download_needs_a_package(self):
        """Caso de erro: não há o que baixar antes de montar."""
        close = self._close()
        with self.assertRaises(UserError):
            close.action_download_package()

    def test_download_points_at_the_package(self):
        """O botão devolve a URL do ZIP deste registro."""
        self._invoice()
        close = self._close()
        close.action_build_package()

        acao = close.action_download_package()

        self.assertEqual(acao['type'], 'ir.actions.act_url')
        self.assertIn('/web/content/%s/%s/package/' % (close._name, close.id),
                      acao['url'])
        self.assertIn('download=true', acao['url'])

    def _bank_entry(self, amount, partner, against=None):
        """Um movimento de banco de verdade: dinheiro na conta de liquidez.

        É este o caminho que a folha mede -- o extrato -- e não o pagamento
        registrado, que fica na transitória até o banco confirmar.
        """
        journal = self.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', self.company.id)],
            limit=1)
        if not journal or not journal.default_account_id:
            self.skipTest("no bank journal with a liquidity account")
        # A conta a receber tem de ser A DA NOTA, senão a conciliação recusa:
        # o Odoo só casa linhas da mesma conta e do mesmo parceiro.
        alvo = against.line_ids.filtered(
            lambda l: l.account_id.account_type == 'asset_receivable'
        ) if against else self.env['account.move.line']
        receivable = alvo.account_id[:1] or self.env['account.account'].search(
            [('account_type', '=', 'asset_receivable'),
             ('company_ids', 'in', self.company.id)], limit=1)
        move = self.env['account.move'].create({
            'journal_id': journal.id,
            'date': self.date_from,
            'company_id': self.company.id,
            'line_ids': [
                (0, 0, {'account_id': journal.default_account_id.id,
                        'partner_id': partner.id,
                        'name': 'Crédito em conta',
                        'debit': amount, 'credit': 0.0}),
                (0, 0, {'account_id': receivable.id,
                        'partner_id': partner.id,
                        'name': 'Baixa do cliente',
                        'debit': 0.0, 'credit': amount}),
            ],
        })
        move.action_post()
        if against:
            (move.line_ids.filtered(lambda l: l.account_id == receivable)
             | alvo).reconcile()
        return move

    def test_money_out_is_not_a_receipt(self):
        """O que SAIU não pode aparecer na folha do que ENTROU.

        Regressão do que o financeiro apontou: a folha de Recebimentos vinha
        com os lançamentos pagos dentro. Um pagamento efetuado também lança no
        diário do banco, e a contrapartida dele tem saldo positivo -- filtrar
        por DIÁRIO, e não pela conta de liquidez, trazia o lado fornecedor das
        contas pagas como se fosse dinheiro entrando.
        """
        conta = self._invoice(move_type='in_invoice', amount=500.0)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=conta.ids
        ).create({'payment_date': self.date_from})._create_payments()

        close = self._close()
        linhas = close._receipt_rows()

        self.assertFalse(
            [l for l in linhas if l['amount'] == 500.0],
            "conta paga não é recebimento: %s" % [l['label'] for l in linhas])

    def test_a_bank_credit_is_a_receipt(self):
        """Caminho feliz: o crédito em conta aparece, e sabe que baixou nota."""
        nota = self._invoice(amount=640.0)
        self._bank_entry(640.0, self.customer, against=nota)

        close = self._close()
        linhas = close._receipt_rows()
        entradas = [l for l in linhas if l['amount'] == 640.0]

        self.assertTrue(entradas, "o crédito em conta tem de estar lá")
        self.assertEqual(entradas[0]['kind_key'], 'invoice',
                         "e tem de saber que liquidou uma nota")

    def test_receipts_say_what_kind_of_money_it_is(self):
        """A natureza do movimento: venda e transferência não se somam iguais."""
        outro = self.env['res.partner'].create({'name': 'Sem Nota'})
        self._bank_entry(90.0, outro)

        close = self._close()
        linhas = close._receipt_rows()
        soltos = [l for l in linhas if l['amount'] == 90.0]

        self.assertTrue(soltos, "o crédito tem de aparecer na folha")
        self.assertEqual(soltos[0]['kind_key'], 'other',
                         "sem nota atrás, a natureza é Outros")

    def test_bank_line_reconciled_against_a_registered_payment(self):
        """Extrato conciliado CONTRA um pagamento já registrado traz a nota.

        Regressão do que o financeiro apontou no fechamento de novembro/2026:
        Plato, Blooks, Amazon, Ramalivros saíam "S/N / Outros". O pagamento
        foi registrado na nota (cai na transitória) e o extrato foi casado
        com a transitória -- a nota está dois elos atrás, não um.
        """
        nota = self._invoice(amount=261.64, nfe_key=self._key(77001))
        pagamento = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=nota.ids
        ).create({'payment_date': self.date_from})._create_payments()
        transitoria = pagamento.move_id.line_ids.filtered(
            lambda l: l.account_id.reconcile
            and l.account_id.account_type != 'asset_receivable')
        if not transitoria:
            self.skipTest("payment without an outstanding-receipts line")

        journal = pagamento.journal_id
        extrato = self.env['account.move'].create({
            'journal_id': journal.id,
            'date': self.date_from,
            'company_id': self.company.id,
            'line_ids': [
                (0, 0, {'account_id': journal.default_account_id.id,
                        'partner_id': self.customer.id,
                        'name': 'RECEBIMENTOS PLATO LIVRARIA',
                        'debit': 261.64, 'credit': 0.0}),
                (0, 0, {'account_id': transitoria.account_id.id,
                        'partner_id': self.customer.id,
                        'name': 'Baixa da transitória',
                        'debit': 0.0, 'credit': 261.64}),
            ],
        })
        extrato.action_post()
        (extrato.line_ids.filtered(
            lambda l: l.account_id == transitoria.account_id)
         | transitoria).reconcile()

        linhas = self._close()._receipt_rows()
        entradas = [l for l in linhas if l['label'] == 'RECEBIMENTOS PLATO LIVRARIA']

        self.assertEqual(len(entradas), 1, linhas)
        self.assertEqual(entradas[0]['kind_key'], 'invoice',
                         "o extrato liquidou a nota, por meio do pagamento")
        self.assertEqual(entradas[0]['invoice_date'], nota.invoice_date)

    def test_invoice_numbers_have_a_ceiling(self):
        """Liquidação de marketplace com centenas de notas não estoura a célula."""
        close = self._close()
        notas = self.env['account.move']
        for _i in range(close.MAX_INVOICE_NUMBERS + 5):
            notas |= self._invoice(post=False, amount=1.0)
        texto = close._invoice_numbers(notas, {})

        self.assertEqual(texto.count(','), close.MAX_INVOICE_NUMBERS,
                         "30 números e o resumo do que sobrou")
        self.assertIn('5', texto.rsplit(',', 1)[-1])
        self.assertEqual(close._invoice_numbers(notas[:0], {}),
                         close._invoice_numbers(self.env['account.move'], {}))
