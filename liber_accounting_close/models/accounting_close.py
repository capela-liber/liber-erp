# -*- coding: utf-8 -*-
"""O fechamento do mês como REGISTRO, e não como rotina de alguém.

Feito à mão, o fechamento quebra de um jeito que ninguém enxerga: a lista do
Odoo exporta a PÁGINA carregada, oitenta registros, e a planilha que chega ao
contador parece inteira. Ele confere um mês pela metade e não acha nada de
errado, porque nada parece errado.

Aqui o mês vira um registro com três atos -- conferir, empacotar, enviar -- e
com a prova do que foi enviado. Não há quarto ato: o fluxo é de mão única, de
propósito, porque o contador não tem acesso ao sistema e nada volta por aqui.
"""

import base64
import io
import logging
import zipfile
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount, format_date

from . import close_workbook

_logger = logging.getLogger(__name__)

# Documentos de saída e de entrada, nos dois sentidos. As devoluções entram
# com as notas: para quem confere, a devolução é parte do faturamento do mês.
OUT_TYPES = ('out_invoice', 'out_refund')
IN_TYPES = ('in_invoice', 'in_refund')

# Uma pendência pode ter milhares de itens (um mês inteiro de rascunhos numa
# base recém-migrada). A planilha lista todos; a tela e o e-mail mostram os
# primeiros e dizem quantos ficaram de fora.
PREVIEW = 5


class AccountingClose(models.Model):
    _name = 'liber.accounting.close'
    _description = "Monthly Accounting Package"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, company_id'

    company_id = fields.Many2one(
        'res.company', string='Company', required=True, index=True,
        default=lambda self: self.env.company,
        domain="[('id', 'in', allowed_company_ids)]", tracking=True,
        help="One package per company: each one has its own bookkeeping.")
    date_from = fields.Date(string='From', required=True, tracking=True,
                            default=lambda self: self._default_from())
    date_to = fields.Date(string='To', required=True, tracking=True,
                          default=lambda self: self._default_to())
    state = fields.Selection([
        ('draft', 'Open'),
        ('checked', 'Checked'),
        ('sent', 'Sent'),
    ], string='Status', default='draft', required=True, tracking=True,
        readonly=True)
    version = fields.Integer(default=1, readonly=True, tracking=True,
                             help="A corrected package sent again is "
                                  "version 2, so nobody has to guess which "
                                  "one the accountant is holding.")

    check_ids = fields.One2many('liber.accounting.close.check', 'close_id',
                                string='Checks', readonly=True)
    blocking_count = fields.Integer(compute='_compute_counts', store=True)
    warning_count = fields.Integer(compute='_compute_counts', store=True)
    checked_on = fields.Datetime(readonly=True)

    package = fields.Binary(string='Package', readonly=True, attachment=True)
    package_name = fields.Char(readonly=True)
    summary = fields.Text(readonly=True)

    sent_on = fields.Datetime(readonly=True, tracking=True)
    sent_by_id = fields.Many2one('res.users', string='Sent by', readonly=True)
    sent_to_id = fields.Many2one('res.partner', string='Sent to',
                                 readonly=True)
    # O contato pode trocar de endereço depois; a prova é o endereço que valia
    # NA HORA. Por isso os dois: quem recebeu, e para onde foi de fato.
    sent_to = fields.Char(string='Address used', readonly=True)

    # `_sql_constraints` em lista morreu no 19 e morreu CALADO: o módulo
    # instala, a trava não existe no banco e o mesmo mês nasce duas vezes,
    # cada cópia dizendo uma verdade. Foi o teste que contou.
    _period_company_uniq = models.Constraint(
        'unique(company_id, date_from, date_to)',
        "This company already has a package for this period. Open it and "
        "send a new version instead of creating a second one.",
    )

    # ------------------------------------------------------------------
    # o período
    # ------------------------------------------------------------------
    @api.model
    def _default_from(self):
        """O mês passado: é o que se fecha, o corrente ainda está andando."""
        return fields.Date.context_today(self).replace(day=1) - relativedelta(months=1)

    @api.model
    def _default_to(self):
        first = self._default_from()
        return first + relativedelta(months=1, days=-1)

    @api.onchange('date_from')
    def _onchange_date_from(self):
        """Escolher um dia qualquer fecha o mês inteiro dele.

        Quem abre o fechamento pensa em 'julho', não em '01/07 a 31/07'. Sem
        isto, um clique no dia 15 gerava um pacote de meio mês sem avisar.
        """
        if self.date_from:
            self.date_from = self.date_from.replace(day=1)
            self.date_to = self.date_from + relativedelta(months=1, days=-1)

    @api.depends('company_id', 'date_from', 'date_to', 'version')
    def _compute_display_name(self):
        for close in self:
            if not close.date_from:
                close.display_name = _("New package")
                continue
            label = '%s - %s' % (close.date_from.strftime('%Y-%m'),
                                 close.company_id.name or '')
            if close.version > 1:
                label = _("%(period)s (version %(version)s)",
                          period=label, version=close.version)
            close.display_name = label

    @api.depends('check_ids.level')
    def _compute_counts(self):
        for close in self:
            levels = close.check_ids.mapped('level')
            close.blocking_count = levels.count('block')
            close.warning_count = levels.count('warn')

    @api.constrains('date_from', 'date_to')
    def _check_period(self):
        for close in self:
            if close.date_to < close.date_from:
                raise UserError(_("The end of the period comes before its "
                                  "start."))

    def _period_label(self):
        self.ensure_one()
        return self.date_from.strftime('%Y-%m')

    def _domain_period(self, field='invoice_date'):
        return [('company_id', '=', self.company_id.id),
                (field, '>=', self.date_from), (field, '<=', self.date_to)]

    # ------------------------------------------------------------------
    # ATO 1 -- conferir
    # ------------------------------------------------------------------
    def action_run_checks(self):
        """Roda a lista de conferências e grava o resultado.

        Vermelho não impede enviar -- impede enviar SEM SABER, que é o defeito
        que este módulo existe para consertar.
        """
        for close in self:
            antes = (close.blocking_count, close.warning_count)
            close.check_ids.unlink()
            self.env['liber.accounting.close.check'].create([
                dict(found, close_id=close.id) for found in close._run_checks()
            ])
            close.write({
                'state': 'checked' if close.state == 'draft' else close.state,
                'checked_on': fields.Datetime.now(),
            })
            # Só se algo mudou. Conferir é para repetir -- resolve-se um
            # rascunho, confere-se de novo -- e registrar toda rodada enchia o
            # chatter de linhas idênticas, o que enterra o que importa: a hora
            # em que o número mexeu.
            if antes != (close.blocking_count, close.warning_count):
                close.message_post(body=_(
                    "Checked: %(blocking)s blocking, %(warning)s to look at.",
                    blocking=close.blocking_count,
                    warning=close.warning_count))
        return True

    def _run_checks(self):
        """Cada conferência devolve um dicionário; juntas, são a folha 00."""
        self.ensure_one()
        found = []
        for builder in (self._check_drafts, self._check_unbalanced,
                        self._check_invoice_without_xml,
                        self._check_xml_without_invoice,
                        self._check_sequence_gaps,
                        self._check_missing_statement,
                        self._check_unreconciled_bank):
            result = builder()
            if result:
                found.append(result)
        return found

    @staticmethod
    def _finding(code, name, level, items, hint=''):
        return {
            'code': code, 'name': name,
            'level': level if items else 'ok',
            'count': len(items),
            'detail': hint if items else '',
            'item_ids': [(0, 0, {'document': doc, 'detail': text})
                         for doc, text in items],
        }

    def _check_drafts(self):
        """Documento em rascunho é mês não fechado."""
        moves = self.env['account.move'].search(
            [('company_id', '=', self.company_id.id), ('state', '=', 'draft'),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
        items = [(move.display_name,
                  '%s - %s' % (move.partner_id.display_name or '',
                               format_amount(self.env, move.amount_total,
                                             move.currency_id)))
                 for move in moves]
        return self._finding(
            'drafts', _("Entries still in draft"), 'block', items,
            _("Post or delete them: a draft entry means the month is not "
              "closed, and it travels in no spreadsheet."))

    def _check_unbalanced(self):
        """Lançamento postado que não fecha recusa conciliação depois."""
        groups = self.env['account.move.line']._read_group(
            [('company_id', '=', self.company_id.id),
             ('parent_state', '=', 'posted'),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to)],
            groupby=['move_id'], aggregates=['balance:sum'])
        items = [(move.name or '', format_amount(self.env, total,
                                                 move.currency_id))
                 for move, total in groups
                 if not move.currency_id.is_zero(total)]
        return self._finding(
            'unbalanced', _("Posted entries that do not balance"), 'block',
            items,
            _("Debit and credit do not match. These refuse reconciliation "
              "and distort every total in the package."))

    def _check_invoice_without_xml(self):
        """Nota de saída postada sem o XML é documento que o contador não tem."""
        moves = self.env['account.move'].search(
            self._domain_period() + [('move_type', 'in', OUT_TYPES),
                                     ('state', '=', 'posted'),
                                     ('nfe_key', 'in', (False, ''))])
        items = [(move.name or '',
                  '%s - %s' % (move.partner_id.display_name or '',
                               format_date(self.env, move.invoice_date)))
                 for move in moves]
        return self._finding(
            'invoice_no_xml', _("Posted invoices with no XML"), 'warn', items,
            _("The invoice is in the spreadsheet and its XML is not in the "
              "package. Either the note was never issued, or the key was "
              "never written back."))

    def _check_xml_without_invoice(self):
        """XML de saída sem fatura: nota emitida que a contabilidade não viu."""
        panels = self.env['nfe.xml.panel'].search(
            [('company_id', '=', self.company_id.id),
             ('nfe_direction', '=', 'out'),
             ('file_create_date', '>=', self.date_from),
             ('file_create_date', '<=', self.date_to)])
        if not panels:
            return self._finding('xml_no_invoice',
                                 _("XML files with no invoice"), 'warn', [])
        keys = [key for key in panels.mapped('key') if key]
        matched = set(self.env['account.move'].search(
            [('company_id', '=', self.company_id.id),
             ('nfe_key', 'in', keys)]).mapped('nfe_key'))
        items = [(panel.danfe_no or panel.key or '',
                  '%s - %s' % (panel.customer_name or '',
                               format_date(self.env, panel.file_create_date)))
                 for panel in panels
                 if panel.key and panel.key not in matched]
        return self._finding(
            'xml_no_invoice', _("XML files with no invoice"), 'warn', items,
            _("A note was issued and the books never saw it. This is the "
              "half that a spreadsheet alone cannot catch."))

    def _check_sequence_gaps(self):
        """Buraco na numeração: o contador vai perguntar, melhor saber antes.

        A janela é o mês, mas o UNIVERSO é o prefixo inteiro. Medir só dentro
        do mês dava mil e seiscentos buracos falsos numa empresa só: o prefixo
        do Odoo é anual ('INV/2026/'), então todo número emitido em qualquer
        outro mês aparecia como faltando -- e a cancelada, que existe e tem
        número, aparecia junto.
        """
        moves = self.env['account.move'].search(
            [('company_id', '=', self.company_id.id),
             ('state', '=', 'posted'),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
        window = defaultdict(set)
        for move in moves:
            if move.sequence_prefix:
                window[(move.journal_id, move.sequence_prefix)].add(
                    move.sequence_number)
        if not window:
            return self._finding('gaps', _("Gaps in the numbering"), 'warn', [])
        # A chave é o DIÁRIO com o prefixo, e não o prefixo sozinho: o Odoo
        # dá o mesmo 'INV/2026/' a diários diferentes e a empresas diferentes,
        # e cada um deles numera por conta própria. Medindo só pelo prefixo,
        # a numeração de um caía como buraco da do outro.
        universe = defaultdict(set)
        for journal, prefix, number in self.env['account.move']._read_group(
                [('company_id', '=', self.company_id.id),
                 ('journal_id', 'in', [key[0].id for key in window]),
                 ('sequence_prefix', 'in', [key[1] for key in window]),
                 ('state', 'in', ('posted', 'cancel'))],
                groupby=['journal_id', 'sequence_prefix', 'sequence_number']):
            universe[(journal, prefix)].add(number)
        items = []
        for (journal, prefix), numbers in sorted(
                window.items(), key=lambda item: (item[0][0].id, item[0][1])):
            low, high = min(numbers), max(numbers)
            missing = sorted(set(range(low, high + 1)) - universe[(journal, prefix)])
            for number in missing:
                items.append(('%s%s' % (prefix, number),
                              _("%(journal)s, missing between %(low)s and "
                                "%(high)s", journal=journal.name, low=low,
                                high=high)))
        return self._finding(
            'gaps', _("Gaps in the numbering"), 'warn', items,
            _("A number that exists on neither side: not posted, not "
              "cancelled. Usually a document deleted while still a draft."))

    def _check_missing_statement(self):
        """Sem extrato, ninguém confere banco -- nem nós, nem ele."""
        journals = self.env['account.journal'].search(
            [('company_id', '=', self.company_id.id), ('type', '=', 'bank')])
        items = []
        for journal in journals:
            has_line = self.env['account.bank.statement.line'].search_count(
                [('journal_id', '=', journal.id),
                 ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
            if not has_line:
                items.append((journal.display_name,
                              _("no statement line in the period")))
        return self._finding(
            'no_statement', _("Bank accounts with no statement"), 'warn',
            items,
            _("Import the statement before closing: without it the bank side "
              "of the month is unverified."))

    def _check_unreconciled_bank(self):
        """Linha de extrato sem conciliar é dinheiro sem destino contábil."""
        lines = self.env['account.bank.statement.line'].search(
            [('company_id', '=', self.company_id.id),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to),
             ('is_reconciled', '=', False)])
        items = [(line.payment_ref or line.move_id.name or '',
                  '%s - %s' % (format_date(self.env, line.date),
                               format_amount(self.env, line.amount,
                                             line.currency_id)))
                 for line in lines]
        return self._finding(
            'unreconciled', _("Bank lines not reconciled"), 'warn', items,
            _("Money that moved with no entry behind it."))

    # ------------------------------------------------------------------
    # ATO 2 -- empacotar
    # ------------------------------------------------------------------
    def action_build_package(self):
        for close in self:
            if close.state == 'draft':
                close.action_run_checks()
            close._build_package()
        return True

    def _build_package(self):
        self.ensure_one()
        receipts = self._receipt_rows()
        payables = self._payable_rows()
        revenue = self._revenue_rows()
        checks = self._check_payload()

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            xml_bytes, xml_count = self._xml_archive()
            if xml_bytes:
                # As entradas entram como estão: assim a relacao.csv que o
                # liber_nfe_xml escreve continua apontando para caminhos que
                # existem dentro deste ZIP.
                with zipfile.ZipFile(io.BytesIO(xml_bytes)) as source:
                    for item in source.infolist():
                        archive.writestr(item, source.read(item.filename))
            archive.writestr('00_CONFERENCIA.xlsx',
                             self._checks_workbook(checks, receipts, payables,
                                                   revenue, xml_count))
            archive.writestr('01_RECEBIMENTOS.xlsx',
                             self._sheet_workbook(close_workbook.receipts_sheet,
                                                  receipts))
            archive.writestr('02_CONTAS-A-PAGAR.xlsx',
                             self._sheet_workbook(close_workbook.payables_sheet,
                                                  payables))
            archive.writestr('03_FATURAMENTO.xlsx',
                             self._sheet_workbook(close_workbook.revenue_sheet,
                                                  revenue))
            if self.company_id.close_include_attachments:
                self._write_bill_attachments(archive)

        name = 'Fechamento-%s-%s' % (
            (self.company_id.name or '').replace(' ', ''), self._period_label())
        if self.version > 1:
            name += '-v%s' % self.version
        self.write({
            'package': base64.b64encode(buffer.getvalue()),
            'package_name': '%s.zip' % name,
            'summary': self._build_summary(receipts, payables, revenue,
                                           xml_count),
        })
        _logger.info("fechamento %s: %s notas, %s contas, %s recebimentos, "
                     "%s XMLs", self.display_name, len(revenue),
                     len(payables), len(receipts), xml_count)

    def _xml_archive(self):
        """Chama o pacote de XMLs do liber_nfe_xml para o mesmo período.

        Herdar o wizard em vez de repetir a montagem: quando ele melhorar --
        e ele já sabe de coisas que custaram caro, como o evento de
        cancelamento feito no mês seguinte -- o fechamento melhora junto.
        """
        self.ensure_one()
        wizard = self.env['nfe.xml.export'].create({
            'company_id': self.company_id.id,
            'include_out': True, 'include_in': True, 'include_internal': True,
        })
        # O default_get monta a lista de meses da empresa inteira; aqui só
        # interessa o do fechamento.
        wizard.month_ids.unlink()
        self.env['nfe.xml.export.month'].create({
            'wizard_id': wizard.id,
            'name': self._period_label(),
            'sort_key': self._period_label(),
            'date_from': self.date_from,
            'date_to': self.date_to,
            'selected': True,
        })
        try:
            wizard.action_export()
        except UserError:
            # Mês sem XML nenhum não é erro de fechamento: há empresas do
            # grupo que não emitem nota própria.
            return None, 0
        count = self.env['nfe.xml.panel'].search_count(
            [('company_id', '=', self.company_id.id),
             ('file_create_date', '>=', self.date_from),
             ('file_create_date', '<=', self.date_to)])
        return base64.b64decode(wizard.file), count

    def _write_bill_attachments(self, archive):
        """O dossiê da despesa: nota, boleto e comprovante, conta por conta.

        Desligado por padrão. Quem só CONFERE não precisa da prova documental
        de cada despesa, e ligá-lo leva o pacote de um mega para trinta -- o
        que tira o e-mail do jogo.
        """
        bills = self.env['account.move'].search(
            self._domain_period() + [('move_type', 'in', IN_TYPES),
                                     ('state', '=', 'posted')])
        attachments = self.env['ir.attachment'].search(
            [('res_model', '=', 'account.move'), ('res_id', 'in', bills.ids)])
        by_move = defaultdict(list)
        for attachment in attachments:
            by_move[attachment.res_id].append(attachment)
        for bill in bills:
            folder = 'comprovantes/%s' % str(bill.name or bill.id).replace('/', '-')
            for attachment in by_move.get(bill.id, []):
                if not attachment.datas:
                    continue
                archive.writestr(
                    '%s/%s' % (folder, (attachment.name or 'anexo').replace('/', '_')),
                    base64.b64decode(attachment.datas))

    # ------------------------------------------------------------------
    # as linhas das planilhas
    # ------------------------------------------------------------------
    def _danfe_numbers(self, moves):
        """Número da NFe por fatura, numa busca só.

        O campo `nfe_danfe_no` é `related` de um Many2one COMPUTADO por busca:
        lê-lo numa lista de duzentas faturas dispara duzentas buscas. Aqui o
        painel se lê de uma vez e vira dicionário.
        """
        keys = [key for key in moves.mapped('nfe_key') if key]
        if not keys:
            return {}
        panels = self.env['nfe.xml.panel'].search_read(
            [('key', 'in', keys)], ['key', 'danfe_no'])
        by_key = {panel['key']: panel['danfe_no'] for panel in panels}
        return {move.id: by_key.get(move.nfe_key) for move in moves}

    def _revenue_rows(self):
        moves = self.env['account.move'].search(
            self._domain_period() + [('move_type', 'in', OUT_TYPES),
                                     ('state', 'in', ('posted', 'cancel'))],
            order='invoice_date, name')
        numbers = self._danfe_numbers(moves)
        states = dict(moves._fields['state']._description_selection(self.env))
        payments = dict(moves._fields['payment_state']._description_selection(self.env))
        rows = []
        for move in moves:
            income = move.invoice_line_ids.account_id.filtered(
                lambda a: a.account_type.startswith('income'))
            rows.append({
                'partner': move.partner_id.display_name or '',
                'invoice_no': numbers.get(move.id) or _("No number"),
                'document': move.name or '',
                'invoice_date': move.invoice_date,
                'due_date': move.invoice_date_due,
                'company': move.company_id.name,
                'fiscal_position': move.fiscal_position_id.display_name or '',
                'amount': move.amount_total,
                'payment_state': payments.get(move.payment_state, ''),
                'state': states.get(move.state, ''),
                'income': ', '.join(sorted(
                    '%s %s' % (a.code, a.name) for a in income)),
                'cancelled': move.state == 'cancel',
            })
        return rows

    def _payable_rows(self):
        moves = self.env['account.move'].search(
            self._domain_period() + [('move_type', 'in', IN_TYPES),
                                     ('state', 'in', ('posted', 'cancel'))],
            order='invoice_date, name')
        states = dict(moves._fields['state']._description_selection(self.env))
        return [{
            'partner': move.partner_id.display_name or '',
            'reference': move.payment_reference or move.ref or '',
            'due_date': move.invoice_date_due,
            'amount': move.amount_total,
            'state': states.get(move.state, ''),
            'bill_date': move.invoice_date,
            'cancelled': move.state == 'cancel',
        } for move in moves]

    def _liquidity_accounts(self):
        """As contas em que o dinheiro de verdade entra e sai."""
        journals = self.env['account.journal'].search(
            [('company_id', '=', self.company_id.id),
             ('type', 'in', ('bank', 'cash'))])
        return journals.default_account_id

    def _receipt_rows(self):
        """O dinheiro que entrou, com o elo para a nota que ele liquidou.

        A âncora é a CONTA DE LIQUIDEZ do diário, e não o diário inteiro. Um
        pagamento EFETUADO também lança no diário do banco -- a contrapartida
        cai numa transitória ou direto no fornecedor -- e essas linhas têm
        saldo positivo. Filtrando só por diário, a folha de recebimentos vinha
        com os pagamentos dentro: num mês
        real, nove em cada dez linhas não eram recebimento, e boa parte
        delas era o lado fornecedor de contas pagas.
        """
        accounts = self._liquidity_accounts()
        if not accounts:
            return []
        lines = self.env['account.move.line'].search(
            [('company_id', '=', self.company_id.id),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to),
             ('account_id', 'in', accounts.ids),
             ('parent_state', '=', 'posted'),
             ('balance', '>', 0)],
            order='date, id')
        rows = []
        for line in lines:
            invoices = self._settled_invoices(line)
            numbers = self._danfe_numbers(invoices) if invoices else {}
            first = invoices[:1]
            rows.append({
                # Chave estável, e não o rótulo: comparar texto TRADUZIDO é
                # frágil de nascença. Em inglês somava certo e em
                # português somava zero -- dentro de um gerador o `_()` não
                # tem `self` no frame, cai no idioma padrão e a comparação
                # deixa de casar, calada.
                'kind_key': 'invoice' if invoices else 'other',
                'kind': self._kind_label('invoice' if invoices else 'other'),
                'due_date': first.invoice_date_due if first else None,
                'payment_date': line.date,
                'invoice_no': self._invoice_numbers(invoices, numbers),
                'invoice_date': first.invoice_date if first else None,
                'partner': (line.partner_id.display_name
                            or (first.partner_id.display_name if first else '')),
                'label': line.name or line.move_id.ref or '',
                'amount': line.balance,
                'account': self._journal_label(line.journal_id),
            })
        return rows

    # Uma liquidação de marketplace baixa 200 pagamentos de uma vez, e a
    # "Baixa de transitórias" de agosto baixou quase dois mil. Listar todos
    # passa do limite de 32.767 caracteres da célula do Excel, que corta calado.
    MAX_INVOICE_NUMBERS = 30

    def _invoice_numbers(self, invoices, numbers):
        """A coluna NF: os números das notas liquidadas, com teto."""
        if not invoices:
            return _("No number")
        labels = [str(numbers.get(inv.id) or _("No number")) for inv in invoices]
        if len(labels) > self.MAX_INVOICE_NUMBERS:
            rest = len(labels) - self.MAX_INVOICE_NUMBERS
            labels = labels[:self.MAX_INVOICE_NUMBERS] + [
                _("(+%s invoices)", rest)]
        return ', '.join(labels)

    def _kind_label(self, key):
        """O rótulo da natureza do recebimento, no idioma de quem lê."""
        return {
            'invoice': _("Customer invoice"),
            'other': _("Other"),
        }[key]

    @staticmethod
    def _journal_label(journal):
        """'12345-6 (Banco)' -- o número da conta é como o financeiro fala."""
        number = journal.bank_acc_number
        return '%s (%s)' % (number, journal.name) if number else journal.name

    @staticmethod
    def _settled_invoices(line):
        """As notas que este movimento de banco liquidou.

        Três caminhos, porque a casa usa os três: o recebimento registrado
        como pagamento, que já sabe quais notas baixou; o extrato conciliado
        direto com a nota, sem pagamento nenhum no meio; e o extrato
        conciliado CONTRA um pagamento que já estava registrado -- a
        contrapartida casa com a transitória do pagamento, e é o pagamento
        quem liquida a nota.

        O terceiro é o caso comum no Itaú (Plato, Blooks, Amazon, Ramalivros):
        o financeiro registra o pagamento na nota e depois concilia o extrato
        com ele. Olhando um nível só, o que se achava era o lançamento do
        PAGAMENTO (tipo `entry`), o filtro o descartava e a folha saía "S/N /
        Outros". No retrato de produção de jul-set/2026 eram 445 das ~900
        entradas, e 441 delas tinham nota de cliente atrás.
        """
        move = line.move_id
        payment = move.origin_payment_id
        if payment:
            return payment.reconciled_invoice_ids.filtered(
                lambda m: m.move_type in OUT_TYPES)
        matched = line.env['account.move']
        for counterpart in move.line_ids - line:
            for partial in counterpart.matched_debit_ids:
                matched |= partial.debit_move_id.move_id
            for partial in counterpart.matched_credit_ids:
                matched |= partial.credit_move_id.move_id
        settled = matched.filtered(lambda m: m.move_type in OUT_TYPES)
        settled |= matched.origin_payment_id.reconciled_invoice_ids
        return settled.filtered(lambda m: m.move_type in OUT_TYPES)

    # ------------------------------------------------------------------
    # as planilhas
    # ------------------------------------------------------------------
    def _sheet_workbook(self, builder, rows):
        book = close_workbook.Workbook(self.env)
        builder(book, rows)
        return book.close()

    def _check_payload(self):
        levels = dict(self.check_ids._fields['level']._description_selection(self.env))
        return [{
            'name': check.name,
            'level': check.level,
            'level_label': levels.get(check.level, ''),
            'count': check.count,
            'detail': check.detail,
            'items': [(item.document, item.detail) for item in check.item_ids],
        } for check in self.check_ids]

    def _checks_workbook(self, checks, receipts, payables, revenue, xml_count):
        book = close_workbook.Workbook(self.env)
        header = [
            (_("Company"), self.company_id.name),
            (_("Period"), '%s - %s' % (format_date(self.env, self.date_from),
                                       format_date(self.env, self.date_to))),
            (_("Version"), self.version),
            (_("Generated on"), format_date(self.env, fields.Date.context_today(self))),
        ]
        totals = [
            (_("Invoices issued"),
             len([r for r in revenue if not r['cancelled']]), False),
            (_("Invoiced amount"),
             sum(r['amount'] for r in revenue if not r['cancelled']), True),
            (_("Invoices cancelled"),
             len([r for r in revenue if r['cancelled']]), False),
            (_("Bills received"),
             len([r for r in payables if not r['cancelled']]), False),
            (_("Bills amount"),
             sum(r['amount'] for r in payables if not r['cancelled']), True),
            (_("Money received"), sum(r['amount'] for r in receipts), True),
            (_("XML files in the package"), xml_count, False),
        ]
        close_workbook.check_sheets(book, header, totals, checks)
        return book.close()

    def _build_summary(self, receipts, payables, revenue, xml_count):
        """O resumo que vai no CORPO do e-mail.

        É o conhecimento de embarque do pacote: o contador lê no corpo o que
        deveria encontrar no ZIP, e reclama quando não bate. Hoje ele recebe
        um anexo mudo e não tem como saber que faltam cento e vinte notas.
        """
        self.ensure_one()
        currency = self.company_id.currency_id
        issued = [r for r in revenue if not r['cancelled']]
        bills = [r for r in payables if not r['cancelled']]
        lines = [
            _("Invoices issued: %(count)s, totalling %(total)s",
              count=len(issued),
              total=format_amount(self.env, sum(r['amount'] for r in issued),
                                  currency)),
            _("Bills received: %(count)s, totalling %(total)s",
              count=len(bills),
              total=format_amount(self.env, sum(r['amount'] for r in bills),
                                  currency)),
            _("Money received: %(count)s entries, totalling %(total)s",
              count=len(receipts),
              total=format_amount(self.env,
                                  sum(r['amount'] for r in receipts),
                                  currency)),
            # A quebra importa: sem ela o contador lê um milhão e oitocentos
            # entrando num mês de quinhentos mil faturado e não tem como saber
            # que a diferença é transferência, e não venda.
            _("   of which settling customer invoices: %(total)s",
              total=format_amount(
                  self.env,
                  sum(r['amount'] for r in receipts
                      if r['kind_key'] == 'invoice'),
                  currency)),
            _("XML files: %(count)s", count=xml_count),
        ]
        cancelled = len(revenue) - len(issued)
        if cancelled:
            lines.append(_("Invoices cancelled: %(count)s", count=cancelled))
        if self.blocking_count or self.warning_count:
            lines.append(_("Checks: %(blocking)s blocking, %(warning)s to "
                           "look at — see 00_CONFERENCIA.xlsx",
                           blocking=self.blocking_count,
                           warning=self.warning_count))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # ATO 3 -- enviar, e guardar a prova
    # ------------------------------------------------------------------
    def action_send(self):
        self.ensure_one()
        accountant = self.company_id.accountant_id
        # Duas recusas diferentes de propósito: "não escolhi ninguém" e
        # "escolhi alguém que não tem endereço" mandam a pessoa a lugares
        # diferentes -- às Definições, ou à ficha do contato.
        if not accountant:
            raise UserError(_(
                "No accountant set for %(company)s. Pick the contact in "
                "Settings, under Accounting.", company=self.company_id.name))
        if not accountant.email:
            raise UserError(_(
                "%(name)s has no e-mail address. Fill it on the contact "
                "before sending.", name=accountant.display_name))
        if not self.package:
            self.action_build_package()
        attachment = self.env['ir.attachment'].create({
            'name': self.package_name,
            'datas': self.package,
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/zip',
        })
        template = self.env.ref(
            'liber_accounting_close.mail_template_accounting_close')
        template.send_mail(
            self.id, force_send=True,
            email_values={'attachment_ids': [attachment.id]})
        self.write({
            'state': 'sent',
            'sent_on': fields.Datetime.now(),
            'sent_by_id': self.env.user.id,
            'sent_to_id': accountant.id,
            'sent_to': accountant.email,
        })
        self.message_post(body=_(
            "Package version %(version)s sent to %(to)s (%(address)s).",
            version=self.version, to=accountant.display_name,
            address=accountant.email))
        return True

    def action_new_version(self):
        """Pacote corrigido nasce como versão seguinte, e diz que nasceu."""
        for close in self:
            if close.state != 'sent':
                raise UserError(_("Only a package already sent gets a new "
                                  "version."))
            close.write({
                'version': close.version + 1,
                'state': 'draft',
                'package': False,
                'package_name': False,
            })
            close.message_post(body=_(
                "Version %(version)s opened: the one on the accountant's side "
                "is now out of date.", version=close.version))
        return True

    def action_download_package(self):
        """Baixar o ZIP sem ter de caçá-lo dentro de uma aba.

        O campo binário já oferece o download, mas escondido numa aba: quem
        quer CONFERIR o que vai ser enviado não deveria precisar procurar.
        """
        self.ensure_one()
        if not self.package:
            raise UserError(_("Build the package first: there is nothing to "
                              "download yet."))
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/package/%s?download=true' % (
                self._name, self.id, self.package_name or 'fechamento.zip'),
            'target': 'self',
        }

    def action_open_checks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Checks"),
            'res_model': 'liber.accounting.close.check',
            'view_mode': 'list,form',
            'domain': [('close_id', '=', self.id)],
        }


class AccountingCloseCheck(models.Model):
    _name = 'liber.accounting.close.check'
    _description = "Monthly Package Check"
    _order = 'level, name'

    close_id = fields.Many2one('liber.accounting.close',
                               string='Monthly Package', required=True,
                               ondelete='cascade', index=True)
    code = fields.Char(string='Code', readonly=True)
    name = fields.Char(string='Check', readonly=True)
    level = fields.Selection([
        ('block', 'Blocking'),
        ('warn', 'Look at it'),
        ('ok', 'Clean'),
    ], required=True, readonly=True)
    count = fields.Integer(string='Items', readonly=True)
    detail = fields.Text(string='Detail', readonly=True)
    item_ids = fields.One2many('liber.accounting.close.check.item', 'check_id',
                               string='Findings', readonly=True)


class AccountingCloseCheckItem(models.Model):
    _name = 'liber.accounting.close.check.item'
    _description = "Monthly Package Finding"
    _order = 'id'

    check_id = fields.Many2one('liber.accounting.close.check', string='Check',
                               required=True, ondelete='cascade', index=True)
    document = fields.Char(string='Document', readonly=True)
    detail = fields.Char(string='Detail', readonly=True)
