# -*- coding: utf-8 -*-
"""Which file is the cover and which is the body, for Meta Brasil.

The product already gathers everything about a title in its "Files" smart
button: contracts, covers, bodies, the cover of the launch edition, the
version someone fixed last week. That mix is useful and stays. What it cannot
do is say which of those files the printer gets -- and putting a book on
Meta Brasil is serious enough that the answer has to be a person's, not a
filename pattern's.

So there are two pointers, chosen by hand among the book's own files. The
only guessing is `_metabrasil_autofill_files`, and it guesses only when there
is nothing to choose: one PDF with CAPA in the name, one with MIOLO.
"""
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..services import onix_metabrasil as onix
from .metabrasil_send import check_files_access

# CAPA / MIOLO as a word of the name: after the start or a separator, before
# a separator or the extension. SOBRECAPA is not a cover (it is a jacket), and
# this is what keeps it out -- the letter before CAPA is not a separator.
_KIND_RE = {
    'cover': re.compile(r'(?:^|[_\-\s])CAPA(?:[_\-\s.]|$)', re.IGNORECASE),
    'body': re.compile(r'(?:^|[_\-\s])MIOLO(?:[_\-\s.]|$)', re.IGNORECASE),
}
_FIELD_BY_KIND = {
    'cover': 'metabrasil_cover_file_id',
    'body': 'metabrasil_body_file_id',
}


def _is_pdf(name):
    return (name or '').lower().endswith('.pdf')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    metabrasil_cover_file_id = fields.Many2one(
        'liber.cloud.file', string='Cover', copy=False, tracking=True,
        ondelete='set null', index='btree_not_null',
        domain="[('product_tmpl_id', '=', id)]",
        help="The cover PDF Meta Brasil prints, chosen among this book's "
             "files (the Files button). It goes out as ISBN_CAPA.pdf.")
    metabrasil_body_file_id = fields.Many2one(
        'liber.cloud.file', string='Body', copy=False, tracking=True,
        ondelete='set null', index='btree_not_null',
        domain="[('product_tmpl_id', '=', id)]",
        help="The body PDF Meta Brasil prints, chosen among this book's "
             "files (the Files button). It goes out as ISBN_MIOLO.pdf.")
    # PublicarMarketPlace na especificação da Meta Brasil. Uma caixa no topo
    # da ficha, ao lado de Vendas e Compras (Jorge, 15/12/2026): marcada,
    # o livro vai para os marketplaces (S); desmarcada, não vai ou sai (N).
    # Todo envio de metadados manda S ou N explicitamente -- omitido, a Meta
    # entende S, e aí desmarcar não tiraria nada de lá (Marcio, 16/12/2026).
    metabrasil_marketplace = fields.Boolean(
        string='Meta Brasil', copy=False, tracking=True,
        help="Checked: Meta Brasil sells this book on the marketplaces "
             "(PublicarMarketPlace = S). Unchecked: it does not, or it "
             "leaves them (N), on the next metadata send.")
    metabrasil_paper = fields.Selection(
        onix.PAPERS, string='Body Paper (Meta Brasil)', copy=False,
        compute='_compute_metabrasil_paper', store=True, readonly=False,
        tracking=True,
        help="The body paper in Meta Brasil's closed list. Filled from the "
             "Body Paper of the print quote when it matches exactly one "
             "entry (\"Pólen Soft 80\" is Polen 80g); otherwise choose it.")
    metabrasil_color_pages = fields.Integer(
        'Color Pages', copy=False, tracking=True,
        help="How many of the pages are printed in color. Zero: the whole "
             "body is black and white (1x1). The rest of the pages go as "
             "black and white.")
    metabrasil_state = fields.Selection(
        [('active', 'Active'),
         ('unavailable', 'Unavailable'),
         ('cancelled', 'Cancelled')],
        string='Situation at Meta Brasil', copy=False, tracking=True,
        help="What Meta Brasil was last told about this book: set when a "
             "metadata, unavailable or cancel send is marked as sent. Empty: "
             "nothing was ever sent from Odoo. A change made in Meta Brasil's "
             "own portal does not come back here.")
    metabrasil_files_state = fields.Selection(
        [('complete', 'Complete'),
         ('partial', 'Incomplete'),
         ('missing', 'Missing')],
        string='Meta Brasil Files', compute='_compute_metabrasil_files_state',
        store=True, compute_sudo=True,
        help="Whether cover and body for Meta Brasil are both chosen. A file "
             "that was archived (gone from the storage) or moved to another "
             "product no longer counts. Only printed books (Metabooks type "
             "pbook) have a state: e-books and services never go to print.")

    #: Capa e miolo são arquivo, e arquivo é do Editorial (18/12/2026). A
    #: seção some da ficha para quem não é; isto fecha o RPC e o import.
    METABRASIL_FILE_FIELDS = ('metabrasil_cover_file_id', 'metabrasil_body_file_id')

    def write(self, vals):
        if any(f in vals for f in self.METABRASIL_FILE_FIELDS):
            check_files_access(self.env)
        return super().write(vals)

    def _metabrasil_is_pbook(self):
        """Only the printed book goes to Meta Brasil; e-book, audiobook and
        services do not, so they get neither the section nor a state."""
        self.ensure_one()
        return self.metabooks_product_type.name == 'pbook'

    # ------------------------------------------------------------------ #
    #  State and rules
    # ------------------------------------------------------------------ #

    def _metabrasil_file_ok(self, file):
        """A pointer counts only while it still points at a live file of
        this very book."""
        self.ensure_one()
        return bool(file and file.active
                    and file.product_tmpl_id == self
                    and _is_pdf(file.name))

    @api.depends('metabooks_product_type.name',
                 'metabrasil_cover_file_id.active',
                 'metabrasil_cover_file_id.product_tmpl_id',
                 'metabrasil_cover_file_id.name',
                 'metabrasil_body_file_id.active',
                 'metabrasil_body_file_id.product_tmpl_id',
                 'metabrasil_body_file_id.name')
    def _compute_metabrasil_files_state(self):
        for product in self:
            if not product._metabrasil_is_pbook():
                product.metabrasil_files_state = False
                continue
            found = sum((
                product._metabrasil_file_ok(product.metabrasil_cover_file_id),
                product._metabrasil_file_ok(product.metabrasil_body_file_id),
            ))
            product.metabrasil_files_state = (
                'complete' if found == 2 else
                'partial' if found == 1 else 'missing')

    @api.constrains('metabrasil_cover_file_id', 'metabrasil_body_file_id')
    def _check_metabrasil_files(self):
        for product in self.sudo():
            cover = product.metabrasil_cover_file_id
            body = product.metabrasil_body_file_id
            for file, label in ((cover, _("cover")), (body, _("body"))):
                if not file:
                    continue
                if file.product_tmpl_id != product:
                    raise ValidationError(_(
                        "The Meta Brasil %(kind)s of %(book)s must be one of "
                        "this book's own files; %(file)s belongs to "
                        "%(other)s.", kind=label, book=product.display_name,
                        file=file.name,
                        other=file.product_tmpl_id.display_name
                        or _("no product")))
                if not _is_pdf(file.name):
                    raise ValidationError(_(
                        "The Meta Brasil %(kind)s must be a PDF; %(file)s is "
                        "not.", kind=label, file=file.name))
            if cover and cover == body:
                raise ValidationError(_(
                    "%(file)s cannot be both the cover and the body of "
                    "%(book)s.", file=cover.name, book=product.display_name))

    # ------------------------------------------------------------------ #
    #  Filling in what has no doubt
    # ------------------------------------------------------------------ #

    def _metabrasil_candidates(self, kind):
        """This book's live PDFs that name themselves CAPA (or MIOLO)."""
        self.ensure_one()
        files = self.env['liber.cloud.file'].search([
            ('product_tmpl_id', '=', self.id)])
        pattern = _KIND_RE[kind]
        return files.filtered(
            lambda f: _is_pdf(f.name) and pattern.search(f.name))

    def _metabrasil_autofill_files(self):
        """Fill each EMPTY pointer that has exactly one candidate.

        Never overwrites a choice, never picks between two: CAPA and CAPA_2,
        CAPA_COMERCIAL and CAPA_LANCAMENTO, two titles linked to one product
        -- all of those wait for a person. Returns how many fields were
        filled and how many were left for a human.
        """
        filled = doubtful = 0
        for product in self.filtered(lambda p: p._metabrasil_is_pbook()):
            vals = {}
            for kind, field in _FIELD_BY_KIND.items():
                if product[field]:
                    continue
                candidates = product._metabrasil_candidates(kind)
                if len(candidates) == 1:
                    vals[field] = candidates.id
                elif len(candidates) > 1:
                    doubtful += 1
            if vals:
                product.write(vals)
                filled += len(vals)
        return filled, doubtful

    def action_metabrasil_autofill_files(self):
        """From the product list: fit what has no doubt, say what is left."""
        check_files_access(self.env)
        filled, doubtful = self._metabrasil_autofill_files()
        missing = len(self.filtered(
            lambda p: p.metabrasil_files_state in ('partial', 'missing')))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success' if filled else 'info',
                'title': _("Meta Brasil files"),
                'message': _(
                    "%(filled)s field(s) filled. %(doubtful)s left empty "
                    "because more than one file could be it. %(missing)s "
                    "product(s) still miss the cover or the body.",
                    filled=filled, doubtful=doubtful, missing=missing),
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    # ------------------------------------------------------------------ #
    #  Sending
    # ------------------------------------------------------------------ #

    metabrasil_send_line_ids = fields.One2many(
        'metabrasil.send.line', 'product_tmpl_id', string='Meta Brasil Sends')
    metabrasil_send_count = fields.Integer(
        'Meta Brasil Sends', compute='_compute_metabrasil_send_count')

    def _compute_metabrasil_send_count(self):
        Line = self.env['metabrasil.send.line']
        if not Line.has_access('read'):
            self.metabrasil_send_count = 0
            return
        data = Line._read_group([('product_tmpl_id', 'in', self.ids)],
                                ['product_tmpl_id'], ['send_id:count_distinct'])
        counts = {book.id: count for book, count in data}
        for product in self:
            product.metabrasil_send_count = counts.get(product.id, 0)

    def _metabrasil_send_problems(self, parts):
        """Why this book cannot go to Meta Brasil now, in words; empty when
        it can. parts: the subset of ['cover', 'body'] being sent."""
        self.ensure_one()
        problems = []
        if not self._metabrasil_is_pbook():
            problems.append(_("not a printed book (pbook)"))
        isbn = self._metabooks_gtin()
        if not re.match(r'^97[89]\d{10}$', isbn or ''):
            problems.append(_("no valid ISBN-13"))
        labels = {'cover': _("cover"), 'body': _("body")}
        for part in parts:
            file = self[_FIELD_BY_KIND[part]]
            if not file:
                problems.append(_("%s not chosen", labels[part]))
            elif not self._metabrasil_file_ok(file):
                problems.append(_("%(part)s %(file)s is archived, not a PDF "
                                  "or no longer this book's",
                                  part=labels[part], file=file.name))
        return problems

    def _metabrasil_wizard_action(self, xmlid, operation=None):
        """The window of a Meta Brasil action, for the selected books. The
        menu entries are server actions (so they can share one block of the
        gear menu, by sequence) that open these windows."""
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        context = {'active_model': self._name, 'active_ids': self.ids,
                   'active_id': self[:1].id}
        if operation:
            context['default_operation'] = operation
        action['context'] = context
        return action

    def action_open_metabrasil_pod(self):
        from .metabrasil_send import pod_portal_action
        return pod_portal_action(self.env)

    def action_view_metabrasil_sends(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _("Meta Brasil Sends"),
            'res_model': 'metabrasil.send', 'view_mode': 'list,form',
            'domain': [('line_ids.product_tmpl_id', '=', self.id)],
        }

    # ------------------------------------------------------------------ #
    #  Metadata (ONIX)
    # ------------------------------------------------------------------ #

    @api.depends('print_body_paper')
    def _compute_metabrasil_paper(self):
        """Suggest from the print quote, never overwrite a choice."""
        for product in self:
            if not product.metabrasil_paper:
                product.metabrasil_paper = onix.paper_from_text(
                    product.print_body_paper)

    @api.constrains('metabrasil_color_pages', 'metabooks_page_count')
    def _check_metabrasil_color_pages(self):
        for product in self:
            if product.metabrasil_color_pages < 0:
                raise ValidationError(_("Color pages cannot be negative."))
            if product.metabooks_page_count and \
                    product.metabrasil_color_pages > product.metabooks_page_count:
                raise ValidationError(_(
                    "%(book)s has %(color)s color pages and only %(pages)s "
                    "pages in all.", book=product.display_name,
                    color=product.metabrasil_color_pages,
                    pages=product.metabooks_page_count))

    def _metabrasil_isbn(self):
        isbn = self._metabooks_gtin()
        return isbn if re.match(r'^97[89]\d{10}$', isbn or '') else False

    def _metabrasil_onix_problems(self, operation):
        """Why this book cannot go in this operation's file, in words."""
        self.ensure_one()
        problems = []
        if not self._metabrasil_is_pbook():
            problems.append(_("not a printed book (pbook)"))
        if not self._metabrasil_isbn():
            problems.append(_("no valid ISBN-13"))
        if operation != 'metadata':
            return problems
        missing = [label for field, label in (
            ('metabooks_book_title', _("title")),
            ('metabooks_height', _("height")),
            ('metabooks_width', _("width")),
            ('metabooks_thickness', _("spine")),
            ('metabooks_weight', _("weight")),
            ('metabooks_page_count', _("pages")),
            ('list_price', _("price")),
            ('metabrasil_paper', _("paper in Meta Brasil's list")),
        ) if not self[field]]
        if missing:
            problems.append(_("missing %s", ', '.join(missing)))
        if self.metabrasil_files_state != 'complete':
            problems.append(_("cover and body not both chosen"))
        return problems

    def _metabrasil_contributors(self):
        """[(ONIX role, "Surname, Given")], in the book's order."""
        self.ensure_one()
        result = []
        for author in self.book_auther_ids:
            surname = (author.author_last_name or '').strip()
            given = (author.name or '').strip()
            name = '%s, %s' % (surname, given) if surname and given else (
                (author.author_full_name or '').strip() or surname or given)
            if name:
                result.append(
                    (author.author_contributor_role.name or 'A01', name))
        return result

    def _metabrasil_onix_data(self):
        """The plain dict the ONIX builder reads."""
        self.ensure_one()
        return {
            'isbn': self._metabrasil_isbn(),
            'title': self.metabooks_book_title or self.name,
            'subtitle': self.metabooks_book_subtitle or False,
            'contributors': self._metabrasil_contributors(),
            'language': self.metabooks_language or 'por',
            'product_form': self.metabooks_product_form or 'BC',
            'height': self.metabooks_height,
            'width': self.metabooks_width,
            'thickness': self.metabooks_thickness,
            'weight': self.metabooks_weight,
            'pages': self.metabooks_page_count,
            'color_pages': self.metabrasil_color_pages,
            'paper': self.metabrasil_paper,
            'marketplace': self.metabrasil_marketplace,
            'flap_cm': (self.print_flap_width or 0) / 10.0
            if self.metabooks_has_flaps else 0,
            'publisher': self.metabooks_publisher or self.company_id.name
            or self.env.company.name,
            'publication_date': self.metabooks_publish_date,
            'price': self.list_price,
        }
