# -*- coding: utf-8 -*-
"""As planilhas do pacote, montadas com xlsxwriter.

As colunas são as que o contador já recebe hoje, e isso é de propósito: quem
CONFERE trabalha de memória, olhando sempre para o mesmo lugar da folha. O que
muda não é a forma da planilha -- é que ela passa a vir inteira.

Os títulos passam por `_()` para que a fonte fique em inglês, como o resto do
produto, e o contador brasileiro leia em português pelo pt_BR.po.
"""

import io

import xlsxwriter

# Larguras em caracteres, na ordem das colunas de cada planilha. Sem elas o
# Excel abre tudo com 8,43 e a data vira '######'.
WIDTH_RECEIPTS = [12, 12, 10, 12, 38, 34, 14, 22, 18]
WIDTH_PAYABLES = [38, 34, 14, 14, 12, 16]
WIDTH_REVENUE = [38, 14, 16, 12, 12, 22, 34, 14, 12, 12, 30]


class Workbook:
    """Uma planilha em memória, com os formatos que as três compartilham."""

    def __init__(self, env):
        # O env viaja junto só por causa da tradução: `_()` solto, fora de um
        # modelo, não tem como descobrir o idioma e devolve o inglês para um
        # contador brasileiro -- calado, e com um stack trace por célula.
        self.env = env
        self._ = env._
        self.buffer = io.BytesIO()
        self.book = xlsxwriter.Workbook(self.buffer, {
            'in_memory': True,
            # Sem isto o xlsxwriter grava datetime como texto quando a coluna
            # mistura date e datetime, e o Excel deixa de ordenar por data.
            'default_date_format': 'dd/mm/yyyy',
        })
        self.f_header = self.book.add_format({
            'bold': True, 'bg_color': '#DDDDDD', 'border': 1, 'align': 'center'})
        self.f_date = self.book.add_format({'num_format': 'dd/mm/yyyy'})
        self.f_money = self.book.add_format({'num_format': '#,##0.00'})
        self.f_money_bold = self.book.add_format(
            {'num_format': '#,##0.00', 'bold': True, 'top': 1})
        self.f_bold = self.book.add_format({'bold': True})
        self.f_title = self.book.add_format({'bold': True, 'font_size': 13})
        self.f_wrap = self.book.add_format({'text_wrap': True, 'valign': 'top'})

    def sheet(self, title, headers, widths):
        page = self.book.add_worksheet(title)
        for index, width in enumerate(widths):
            page.set_column(index, index, width)
        for index, label in enumerate(headers):
            page.write(0, index, label, self.f_header)
        # A faixa congelada e o autofiltro são o que torna a folha conferível:
        # o cabeçalho não sai da tela ao rolar mil linhas.
        page.freeze_panes(1, 0)
        if headers:
            page.autofilter(0, 0, 0, len(headers) - 1)
        return page

    def write_row(self, page, row, values, kinds):
        """Escreve uma linha dizendo o TIPO de cada célula.

        Passar tudo por `write()` deixava o Excel adivinhar, e ele erra: um
        número de nota fiscal com zeros à esquerda virava inteiro e perdia os
        zeros; uma data em branco virava a string 'False'.
        """
        for index, (value, kind) in enumerate(zip(values, kinds)):
            if value is None or value is False or value == '':
                page.write_blank(row, index, None)
            elif kind == 'date':
                page.write_datetime(row, index, value, self.f_date)
            elif kind == 'money':
                page.write_number(row, index, value, self.f_money)
            else:
                page.write_string(row, index, str(value))

    def total_row(self, page, row, column, total, label_column=0):
        page.write_string(row, label_column, self._("Total"), self.f_bold)
        page.write_number(row, column, total, self.f_money_bold)

    def close(self):
        self.book.close()
        return self.buffer.getvalue()


def receipts_sheet(book, rows):
    """01 -- o dinheiro que entrou, uma linha por movimento de banco/caixa.

    Uma linha por MOVIMENTO, e não por nota: um pagamento que liquida três
    notas traz os três números na coluna NF. Assim a soma da coluna Valor
    continua sendo o que entrou de verdade na conta -- que é justamente o
    número que se confere contra o banco.

    A última coluna diz a NATUREZA do movimento. Sem ela a folha fica
    incompreensível numa casa com transferência entre empresas do grupo: num
    mês de meio milhão faturado entram quase dois milhões na conta corrente, e
    quem confere não tem como saber que a diferença não é venda.
    """
    page = book.sheet(book._("Receipts"), [
        book._("Due date"), book._("Received on"), book._("Invoice no."), book._("Issued on"),
        book._("Customer"), book._("Description"), book._("Amount"),
        book._("Account"), book._("Kind"),
    ], WIDTH_RECEIPTS)
    kinds = ['date', 'date', 'str', 'date', 'str', 'str', 'money', 'str', 'str']
    total = 0.0
    for index, row in enumerate(rows, start=1):
        book.write_row(page, index, [
            row['due_date'], row['payment_date'], row['invoice_no'],
            row['invoice_date'], row['partner'], row['label'],
            row['amount'], row['account'], row['kind'],
        ], kinds)
        total += row['amount']
    book.total_row(page, len(rows) + 1, 6, total)
    return page


def payables_sheet(book, rows):
    """02 -- as contas a pagar do mês, canceladas incluídas."""
    page = book.sheet(book._("Payables"), [
        book._("Vendor"), book._("Payment reference"), book._("Due date"), book._("Total"),
        book._("Status"), book._("Bill date"),
    ], WIDTH_PAYABLES)
    kinds = ['str', 'str', 'date', 'money', 'str', 'date']
    total = 0.0
    for index, row in enumerate(rows, start=1):
        book.write_row(page, index, [
            row['partner'], row['reference'], row['due_date'], row['amount'],
            row['state'], row['bill_date'],
        ], kinds)
        # Cancelada aparece na folha mas não entra no total: ela é documento
        # a mostrar, não despesa a somar.
        if not row['cancelled']:
            total += row['amount']
    book.total_row(page, len(rows) + 1, 3, total)
    return page


def revenue_sheet(book, rows):
    """03 -- o faturamento do mês, canceladas incluídas.

    Duas colunas de identidade, e não uma. A NF é o número FISCAL, que só
    existe quando há nota; o Documento é o número do lançamento, que existe
    sempre. Escrever só "S/N" na primeira deixava a linha sem nada por onde
    pegá-la -- e a equipe perguntou, com razão, por que havia tanto documento
    sem número.
    """
    page = book.sheet(book._("Revenue"), [
        book._("Customer"), book._("Invoice no."), book._("Document"),
        book._("Issued on"), book._("Due date"),
        book._("Company"), book._("Fiscal position"), book._("Amount"),
        book._("Payment"), book._("Status"), book._("Income account"),
    ], WIDTH_REVENUE)
    kinds = ['str', 'str', 'str', 'date', 'date', 'str', 'str', 'money',
             'str', 'str', 'str']
    total = 0.0
    for index, row in enumerate(rows, start=1):
        book.write_row(page, index, [
            row['partner'], row['invoice_no'], row['document'],
            row['invoice_date'], row['due_date'], row['company'],
            row['fiscal_position'], row['amount'], row['payment_state'],
            row['state'], row['income'],
        ], kinds)
        if not row['cancelled']:
            total += row['amount']
    book.total_row(page, len(rows) + 1, 7, total)
    return page


def check_sheets(book, header, totals, checks):
    """00 -- o resumo e as pendências, que é o que se confere.

    Duas abas de propósito: a primeira responde "o mês bate?" numa tela; a
    segunda lista, item por item, o que não bate. Misturar as duas dava uma
    folha que ninguém lia até o fim.
    """
    page = book.sheet(book._("Summary"), [], [26, 22, 22, 40])
    page.write(0, 0, book._("Monthly accounting package"), book.f_title)
    row = 2
    for label, value in header:
        page.write_string(row, 0, label, book.f_bold)
        page.write_string(row, 1, str(value))
        row += 1
    row += 1
    page.write_string(row, 0, book._("Figures for the period"), book.f_bold)
    row += 1
    for label, value, is_money in totals:
        page.write_string(row, 0, label)
        if is_money:
            page.write_number(row, 1, value, book.f_money)
        else:
            page.write_number(row, 1, value)
        row += 1
    row += 1
    page.write_string(row, 0, book._("Checks"), book.f_bold)
    row += 1
    for check in checks:
        page.write_string(row, 0, check['name'])
        page.write_string(row, 1, check['level_label'])
        page.write_number(row, 2, check['count'])
        page.write_string(row, 3, check['detail'] or '', book.f_wrap)
        row += 1

    issues = book.sheet(book._("Findings"), [
        book._("Check"), book._("Severity"), book._("Document"), book._("Detail"),
    ], [34, 14, 26, 60])
    line = 1
    for check in checks:
        for item in check['items']:
            book.write_row(issues, line, [
                check['name'], check['level_label'], item[0], item[1],
            ], ['str', 'str', 'str', 'str'])
            line += 1
    if line == 1:
        issues.write_string(1, 0, book._("Nothing found: the period is clean."))
    return page
