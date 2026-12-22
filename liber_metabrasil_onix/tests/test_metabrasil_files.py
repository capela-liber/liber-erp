# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import MetabrasilFilesCase


@tagged('post_install', '-at_install')
class TestMetabrasilFiles(MetabrasilFilesCase):

    # ---------------------------------------------------------------- #
    #  Choosing by hand
    # ---------------------------------------------------------------- #

    def test_choose_cover_and_body(self):
        cover = self._file('AKUTAGAWA_RASHOMON_CAPA_2.pdf')
        body = self._file('AKUTAGAWA_RASHOMON_MIOLO.pdf')
        self.assertEqual(self.book.metabrasil_files_state, 'missing')
        self.book.metabrasil_cover_file_id = cover
        self.assertEqual(self.book.metabrasil_files_state, 'partial')
        self.book.metabrasil_body_file_id = body
        self.assertEqual(self.book.metabrasil_files_state, 'complete')

    def test_contract_of_the_same_book_is_allowed_only_if_pdf(self):
        """The rule is the person's choice, not the name: any PDF of the
        book may be chosen. A non-PDF never."""
        docx = self._file('CONTRATO_AKUTAGAWA.docx')
        with self.assertRaises(ValidationError):
            self.book.metabrasil_body_file_id = docx

    def test_file_of_another_book_is_refused(self):
        foreign = self._file('AGAMBEN_NINFAS_MIOLO.pdf', self.other_book)
        with self.assertRaises(ValidationError):
            self.book.metabrasil_body_file_id = foreign

    def test_same_file_cannot_be_cover_and_body(self):
        pdf = self._file('AKUTAGAWA_RASHOMON.pdf')
        with self.assertRaises(ValidationError):
            self.book.write({'metabrasil_cover_file_id': pdf.id,
                             'metabrasil_body_file_id': pdf.id})

    def test_service_has_no_state(self):
        self.assertFalse(self.service.metabrasil_files_state)

    def test_archived_file_stops_counting(self):
        """A file gone from the storage is archived by the sync: the book
        must show up again as incomplete."""
        cover = self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        body = self._file('AKUTAGAWA_RASHOMON_MIOLO.pdf')
        self.book.write({'metabrasil_cover_file_id': cover.id,
                         'metabrasil_body_file_id': body.id})
        self.assertEqual(self.book.metabrasil_files_state, 'complete')
        body.active = False
        self.assertEqual(self.book.metabrasil_files_state, 'partial')

    def test_file_moved_to_another_product_stops_counting(self):
        cover = self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        self.book.metabrasil_cover_file_id = cover
        self.assertEqual(self.book.metabrasil_files_state, 'partial')
        cover.product_tmpl_id = self.other_book
        self.assertEqual(self.book.metabrasil_files_state, 'missing')

    def test_ebook_has_no_state(self):
        """Only the printed book goes to print."""
        self.assertFalse(self.ebook.metabrasil_files_state)

    def _incomplete_filter(self):
        """The domain of the "Files incomplete" filter, as the view has it."""
        return [('metabrasil_files_state', 'in', ('partial', 'missing'))]

    def test_incomplete_filter_every_printed_book(self):
        """Every printed book counts, at Meta Brasil or not: the printer
        only quotes what it already received, so a new title would never
        show up if the PoD tag were the criterion."""
        self._at_metabrasil(self.book)
        self.book.metabrasil_cover_file_id = self._file(
            'AKUTAGAWA_RASHOMON_CAPA.pdf')
        # other_book: missing everything and never at Meta Brasil.
        todo = self.env['product.template'].search(
            self._incomplete_filter() + [('id', 'in', (
                self.book | self.other_book | self.ebook | self.service).ids)])
        self.assertEqual(todo, self.book | self.other_book)

    def test_incomplete_filter_drops_book_once_complete(self):
        self._at_metabrasil(self.book)
        self.book.write({
            'metabrasil_cover_file_id': self._file('R_CAPA.pdf').id,
            'metabrasil_body_file_id': self._file('R_MIOLO.pdf').id})
        todo = self.env['product.template'].search(
            self._incomplete_filter() + [('id', '=', self.book.id)])
        self.assertFalse(todo)

    def test_view_filters_match(self):
        """The view carries exactly these two filters, inside the
        Meta Brasil block."""
        arch = self.env['product.template'].get_views(
            [(False, 'search')])['views']['search']['arch']
        self.assertIn('metabrasil_files_complete', arch)
        self.assertIn('metabrasil_files_incomplete', arch)
        self.assertNotIn('metabrasil_files_missing', arch)
        self.assertLess(arch.index('metabrasil_dropship'),
                        arch.index('metabrasil_files_complete'))

    # ---------------------------------------------------------------- #
    #  Filling what has no doubt
    # ---------------------------------------------------------------- #

    def test_autofill_one_candidate_each(self):
        cover = self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        body = self._file('AKUTAGAWA_RASHOMON_MIOLO_51cc004.pdf')
        self._file('CONTRATO_AKUTAGAWA.pdf')
        filled, doubtful = self.book._metabrasil_autofill_files()
        self.assertEqual((filled, doubtful), (2, 0))
        self.assertEqual(self.book.metabrasil_cover_file_id, cover)
        self.assertEqual(self.book.metabrasil_body_file_id, body)

    def test_autofill_leaves_versions_to_a_person(self):
        self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        self._file('AKUTAGAWA_RASHOMON_CAPA_2.pdf')
        body = self._file('AKUTAGAWA_RASHOMON_MIOLO.pdf')
        filled, doubtful = self.book._metabrasil_autofill_files()
        self.assertEqual((filled, doubtful), (1, 1))
        self.assertFalse(self.book.metabrasil_cover_file_id)
        self.assertEqual(self.book.metabrasil_body_file_id, body)

    def test_autofill_ignores_jacket_and_non_pdf(self):
        self._file('CAMUS_DESMEDIDA_SOBRECAPA.pdf')
        self._file('CAMUS_DESMEDIDA_CAPA.indd')
        filled, _doubtful = self.book._metabrasil_autofill_files()
        self.assertEqual(filled, 0)
        self.assertFalse(self.book.metabrasil_cover_file_id)

    def test_autofill_never_overwrites_a_choice(self):
        chosen = self._file('AKUTAGAWA_RASHOMON_CAPA_COMERCIAL.pdf')
        self.book.metabrasil_cover_file_id = chosen
        self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        self.book._metabrasil_autofill_files()
        self.assertEqual(self.book.metabrasil_cover_file_id, chosen)

    def test_autofill_skips_services_and_ebooks(self):
        self._file('REVISAO_CAPA.pdf', self.service)
        self._file('RASHOMON_EBOOK_CAPA.pdf', self.ebook)
        filled, _doubtful = (
            self.service | self.ebook)._metabrasil_autofill_files()
        self.assertEqual(filled, 0)

    def test_list_action_reports(self):
        self._file('AKUTAGAWA_RASHOMON_CAPA.pdf')
        action = (self.book | self.other_book).action_metabrasil_autofill_files()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('1', action['params']['message'])

    # ---------------------------------------------------------------- #
    #  Marketplaces
    # ---------------------------------------------------------------- #

    def test_marketplace_starts_unchecked(self):
        self.assertFalse(self.book.metabrasil_marketplace)

    def test_marketplace_choice_is_tracked(self):
        """Who turned marketplace sales on or off must stay on record."""
        self.assertTrue(self.env['product.template']._fields[
            'metabrasil_marketplace'].tracking)

    def test_marketplace_not_copied(self):
        self.book.metabrasil_marketplace = True
        self.assertFalse(self.book.copy().metabrasil_marketplace)

    def test_marketplace_box_in_header(self):
        arch = self.env['product.template'].get_views(
            [(False, 'form')])['views']['form']['arch']
        self.assertIn('metabrasil_marketplace', arch)
