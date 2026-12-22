# -*- coding: utf-8 -*-
"""The screen, in the profile that edits books: Editorial (liber_roles).

The ORM tests prove the rules. This proves the path: the section shows in the
Purchase tab, the dropdown offers the book's own files, the choice saves and
the badge moves. And, from the ORM side, that a buyer who cannot read the
shelf still opens the book form instead of an Access Error.
"""
from unittest.mock import patch

from odoo.tests import HttpCase, new_test_user, tagged

LOGIN = 'metabrasil_files_tour'
SEND_LOGIN = 'metabrasil_send_tour'
CANCEL_LOGIN = 'metabrasil_cancel_tour'


@tagged('post_install', '-at_install', 'liber_metabrasil_onix_tour')
class TestMetabrasilFilesTour(HttpCase):

    def _world(self):
        values = self.env['liber.cloud.folder']._fields[
            'provider'].get_values(self.env)
        if not values:
            self.skipTest("no cloud provider installed to hold files")
        buyers = self.env.ref('purchase.group_purchase_user')
        folder = self.env['liber.cloud.folder'].create({
            'name': 'Tour shelf', 'provider': values[0],
            'path': '/metabrasil-tour', 'external_id': 'editora/tour',
            'read_group_ids': [(4, buyers.id)],
        })
        Type = self.env['metabooks.book.type']
        pbook = Type.search([('name', '=', 'pbook')], limit=1) \
            or Type.create({'name': 'pbook'})
        book = self.env['product.template'].create({
            'name': 'Livro do Tour Meta Brasil', 'type': 'consu',
            'metabooks_product_type': pbook.id})
        for name in ('TOUR_LIVRO_CAPA.pdf', 'TOUR_LIVRO_CAPA_2.pdf',
                     'TOUR_LIVRO_MIOLO.pdf', 'TOUR_CONTRATO.pdf'):
            self.env['liber.cloud.file'].create({
                'folder_id': folder.id, 'name': name,
                'path': '/metabrasil-tour/%s' % name,
                'product_tmpl_id': book.id,
            })
        return book

    def test_choose_files_on_screen(self):
        book = self._world()
        if not self.env.ref('liber_roles.group_editorial_assistente',
                            raise_if_not_found=False):
            self.skipTest("liber_roles not installed")
        # The profile that edits books in the house, alone: if it cannot
        # reach the Purchase tab or the shelf, this is where it shows.
        new_test_user(
            self.env, LOGIN, password=LOGIN, lang='en_US',
            groups='liber_roles.group_editorial_assistente')
        self.start_tour('/odoo/product.template/%d' % book.id,
                        'metabrasil_files_tour', login=LOGIN)
        self.assertEqual(book.metabrasil_cover_file_id.name,
                         'TOUR_LIVRO_CAPA_2.pdf')
        self.assertEqual(book.metabrasil_files_state, 'partial')

    def test_buyer_without_shelf_still_opens_the_book(self):
        """The field is restricted to cloud users; a buyer outside that
        group reads the product without tripping on the file pointer."""
        book = self._world()
        book.metabrasil_cover_file_id = book.env['liber.cloud.file'].search(
            [('name', '=', 'TOUR_LIVRO_CAPA.pdf')])
        buyer = new_test_user(
            self.env, 'metabrasil_buyer_only',
            groups='base.group_user,purchase.group_purchase_user')
        data = book.with_user(buyer).web_read({
            'name': {}, 'metabrasil_files_state': {}})
        self.assertEqual(data[0]['metabrasil_files_state'], 'partial')

    def test_send_files_on_screen(self):
        """Editorial packs a book from the gear menu and lands on the send."""
        book = self._world()
        if not self.env.ref('liber_roles.group_editorial_assistente',
                            raise_if_not_found=False):
            self.skipTest("liber_roles not installed")
        book.barcode = '9788577150000'
        files = self.env['liber.cloud.file'].search(
            [('product_tmpl_id', '=', book.id)])
        book.write({
            'metabrasil_cover_file_id': files.filtered(
                lambda f: f.name == 'TOUR_LIVRO_CAPA_2.pdf').id,
            'metabrasil_body_file_id': files.filtered(
                lambda f: f.name == 'TOUR_LIVRO_MIOLO.pdf').id,
        })
        new_test_user(
            self.env, SEND_LOGIN, password=SEND_LOGIN, lang='en_US',
            groups='liber_roles.group_editorial_assistente')

        class Storage:
            def download(self, file):
                return b'%PDF-1.7 ' + file.name.encode()

        with patch.object(type(self.env['liber.cloud.folder']), '_client',
                          lambda folder: Storage()):
            self.start_tour('/odoo/product.template/%d' % book.id,
                            'metabrasil_send_tour', login=SEND_LOGIN)
            send = self.env['metabrasil.send'].search(
                [('line_ids.product_tmpl_id', '=', book.id)])
            self.assertEqual(send.state, 'queued')
            self.env['metabrasil.send'].with_context(
                metabrasil_no_commit=True)._cron_process_queue()
        self.assertEqual(len(send.line_ids), 2)
        self.assertEqual(send.state, 'generated')

    def test_cancel_on_screen(self):
        """Editorial cancels a book from the gear menu and lands on the
        send carrying the day's CANCELLED_ file."""
        book = self._world()
        if not self.env.ref('liber_roles.group_editorial_assistente',
                            raise_if_not_found=False):
            self.skipTest("liber_roles not installed")
        book.barcode = '9788577150000'
        new_test_user(
            self.env, CANCEL_LOGIN, password=CANCEL_LOGIN, lang='en_US',
            groups='liber_roles.group_editorial_assistente')
        self.start_tour('/odoo/product.template/%d' % book.id,
                        'metabrasil_cancel_tour', login=CANCEL_LOGIN)
        send = self.env['metabrasil.send'].search(
            [('kind', '=', 'cancel'), ('line_ids.product_tmpl_id', '=', book.id)])
        self.assertEqual(len(send), 1)
        self.assertFalse(book.metabrasil_state,
                         "generated, not yet told to Meta Brasil")
