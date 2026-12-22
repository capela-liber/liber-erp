# -*- coding: utf-8 -*-
"""Enviar metadados, reativar, indisponibilizar, cancelar: one window.

The operation comes from the menu entry (context default_operation). The
window lists every selected book as ready or blocked, with the reason, and
"Generate" writes the day's XML for the ready ones -- the blocked ones are
left out, never guessed. Reactivating IS sending the metadata again: that is
how Meta Brasil brings back an unavailable or cancelled title (Marcio Paz,
16/12/2026).
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.metabrasil_send import KINDS

OPERATIONS = [k for k in KINDS if k[0] != 'files']


class MetabrasilOnixWizard(models.TransientModel):
    _name = 'metabrasil.onix.wizard'
    _description = 'Meta Brasil metadata, unavailable or cancel'

    operation = fields.Selection(OPERATIONS, required=True,
                                 default='metadata', readonly=True)
    line_ids = fields.One2many(
        'metabrasil.onix.wizard.line', 'wizard_id', string='Books')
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

    def action_generate(self):
        self.ensure_one()
        ready = self.line_ids.filtered(lambda l: not l.problem)
        if not ready:
            raise UserError(_("No book is ready. The reason for each one is "
                              "in the list."))
        send = self.env['metabrasil.send']._create_onix(
            self.operation, ready.product_tmpl_id)
        left_out = len(self.line_ids) - len(ready)
        send.message_post(body=_(
            "%(file)s generated with %(books)s book(s). %(left)s selected "
            "book(s) left out.", file=send.filename,
            books=len(send.line_ids), left=left_out))
        send._post_on_books(_(
            "In the Meta Brasil file %(files)s (%(ref)s), not yet sent.",
            ref=send.name, files='%(files)s'))
        return {
            'type': 'ir.actions.act_window', 'res_model': send._name,
            'res_id': send.id, 'view_mode': 'form', 'target': 'current',
        }


class MetabrasilOnixWizardLine(models.TransientModel):
    _name = 'metabrasil.onix.wizard.line'
    _description = 'Meta Brasil metadata, unavailable or cancel: book'

    wizard_id = fields.Many2one(
        'metabrasil.onix.wizard', required=True, ondelete='cascade')
    product_tmpl_id = fields.Many2one(
        'product.template', 'Book', required=True, readonly=True)
    isbn = fields.Char('ISBN', compute='_compute_check')
    state = fields.Selection(related='product_tmpl_id.metabrasil_state')
    marketplace = fields.Boolean(
        related='product_tmpl_id.metabrasil_marketplace')
    problem = fields.Char('Blocked because', compute='_compute_check')

    @api.depends('product_tmpl_id', 'wizard_id.operation')
    def _compute_check(self):
        for line in self:
            book = line.product_tmpl_id
            line.isbn = book._metabrasil_isbn() if book else False
            line.problem = '; '.join(book._metabrasil_onix_problems(
                line.wizard_id.operation or 'metadata')) if book else False
