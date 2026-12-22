# -*- coding: utf-8 -*-
"""Enviar arquivos à Meta Brasil: confer now, pack or upload in the background.

The window lists every selected book as ready or blocked, with the reason, so
nobody finds out at the printer. "Generate" checks access to the folders as
the person pressing it, records which file goes under which name
(ISBN_CAPA.pdf / ISBN_MIOLO.pdf) and queues the send: downloading tens of
megabytes per body must not hold the screen (Jorge, 16/12/2026). The queue
(metabrasil.send._cron_process_queue) does the rest. Blocked books are left
out, never guessed.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.metabrasil_send import PARTS, remote_name

# Bodies run to tens of megabytes each. A .zip to download is built in memory
# and kept as an attachment, so it stays small; straight to SFTP each PDF goes
# on its own, and the limit is only there to keep one queued job bounded.
MAX_BOOKS_ZIP = 25
MAX_BOOKS_SFTP = 100


class MetabrasilFilesWizard(models.TransientModel):
    _name = 'metabrasil.files.wizard'
    _description = 'Send files to Meta Brasil'

    parts = fields.Selection(PARTS, required=True, default='both',
                             string='Send')
    sftp_after = fields.Boolean(
        'Send by SFTP when ready',
        default=lambda self: bool(self.env['metabrasil.send']._sftp_config()),
        help="Checked, the files go straight to Meta Brasil's SFTP as soon "
             "as they are ready, without a .zip. Unchecked, a .zip is "
             "prepared to download.")
    sftp_ready = fields.Boolean(
        default=lambda self: bool(self.env['metabrasil.send']._sftp_config()))
    line_ids = fields.One2many(
        'metabrasil.files.wizard.line', 'wizard_id', string='Books')
    ready_count = fields.Integer(compute='_compute_counts')
    blocked_count = fields.Integer(compute='_compute_counts')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        if ctx.get('active_model') == 'product.template':
            ids = ctx.get('active_ids') or [ctx.get('active_id')]
            res['line_ids'] = [(0, 0, {'product_tmpl_id': pid})
                               for pid in ids if pid]
        return res

    @api.depends('line_ids.problem')
    def _compute_counts(self):
        for wizard in self:
            wizard.blocked_count = len(wizard.line_ids.filtered('problem'))
            wizard.ready_count = len(wizard.line_ids) - wizard.blocked_count

    def _parts(self):
        return ['cover', 'body'] if self.parts == 'both' else [self.parts]

    def action_generate(self):
        """Check now, work later: the send is queued and a scheduled action
        downloads, checks and packs (or uploads) the PDFs, so a big
        selection never holds the screen. What is checked here, as the
        person pressing: the book, the ISBN, the chosen files and read
        access to their folders -- the job then runs as the system."""
        self.ensure_one()
        ready = self.line_ids.filtered(lambda l: not l.problem)
        if not ready:
            raise UserError(_("No book is ready to send. The reason for each "
                              "one is in the list."))
        sftp = self.sftp_after and bool(
            self.env['metabrasil.send']._sftp_config())
        limit = MAX_BOOKS_SFTP if sftp else MAX_BOOKS_ZIP
        if len(ready) > limit:
            raise UserError(_(
                "%(n)s books at once is too much for one send (the limit is "
                "%(max)s): select fewer and send in parts.",
                n=len(ready), max=limit))
        line_vals = []
        for line in ready:
            book = line.product_tmpl_id
            isbn = book._metabooks_gtin()
            for part in self._parts():
                file = book[{'cover': 'metabrasil_cover_file_id',
                             'body': 'metabrasil_body_file_id'}[part]]
                file.folder_id._ensure_access('read')
                line_vals.append({
                    'product_tmpl_id': book.id, 'isbn': isbn,
                    'part': part, 'remote_name': remote_name(isbn, part),
                    'file_id': file.id, 'source_name': file.name,
                    'source_path': file.path, 'source_rev': file.rev,
                    'source_hash': file.content_hash,
                })
        send = self.env['metabrasil.send'].create({
            'kind': 'files', 'parts': self.parts, 'state': 'queued',
            'sftp_after': sftp,
            'line_ids': [(0, 0, vals) for vals in line_vals],
        })
        skipped = self.line_ids - ready
        send.message_post(body=_(
            "Queued: %(files)s file(s) of %(books)s book(s), %(how)s. "
            "%(skipped)s book(s) left out.",
            files=len(line_vals), books=len(ready), skipped=len(skipped),
            how=_("straight to SFTP") if sftp else _("in a .zip to download")))
        send._trigger_queue()
        return {
            'type': 'ir.actions.act_window', 'res_model': send._name,
            'res_id': send.id, 'view_mode': 'form', 'target': 'current',
        }


class MetabrasilFilesWizardLine(models.TransientModel):
    _name = 'metabrasil.files.wizard.line'
    _description = 'Send files to Meta Brasil: book'

    wizard_id = fields.Many2one(
        'metabrasil.files.wizard', required=True, ondelete='cascade')
    product_tmpl_id = fields.Many2one(
        'product.template', 'Book', required=True, readonly=True)
    isbn = fields.Char('ISBN', compute='_compute_check')
    cover_name = fields.Char('Cover', compute='_compute_check')
    body_name = fields.Char('Body', compute='_compute_check')
    problem = fields.Char('Blocked because', compute='_compute_check')

    @api.depends('product_tmpl_id', 'wizard_id.parts')
    def _compute_check(self):
        for line in self:
            book = line.product_tmpl_id
            parts = line.wizard_id._parts() if line.wizard_id.parts else []
            line.isbn = book._metabooks_gtin() if book else False
            line.cover_name = book.metabrasil_cover_file_id.name
            line.body_name = book.metabrasil_body_file_id.name
            line.problem = '; '.join(book._metabrasil_send_problems(parts)) \
                if book else False
