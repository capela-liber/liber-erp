# -*- coding: utf-8 -*-
import base64
import io
import zipfile
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.liber_cloud_files.exceptions import CloudFileGone

from .common import MetabrasilFilesCase

ISBN = '9788577150000'
ISBN2 = '9788577150017'


class FakeClient:
    """The storage, as far as sending is concerned: bytes by file name."""

    def __init__(self, blobs):
        self.blobs = blobs

    def download(self, file):
        blob = self.blobs.get(file.name)
        if blob is None:
            raise CloudFileGone('gone')
        return blob


class FakeSftp:
    def __init__(self):
        self.files = {}
        self.closed = False

    def putfo(self, handle, name):
        self.files[name] = handle.read()

    def close(self):
        self.closed = True


def pdf(tag):
    return b'%PDF-1.7\n' + tag.encode()


@tagged('post_install', '-at_install')
class TestMetabrasilSend(MetabrasilFilesCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.book.barcode = ISBN
        cls.other_book.barcode = ISBN2
        cls.cover = cls._file('AKUTAGAWA_RASHOMON_CAPA_2.pdf')
        cls.body = cls._file('AKUTAGAWA_RASHOMON_MIOLO.pdf')
        cls.book.write({'metabrasil_cover_file_id': cls.cover.id,
                        'metabrasil_body_file_id': cls.body.id})
        cls.blobs = {'AKUTAGAWA_RASHOMON_CAPA_2.pdf': pdf('capa'),
                     'AKUTAGAWA_RASHOMON_MIOLO.pdf': pdf('miolo')}

    def _patch(self, blobs=None):
        return patch.object(type(self.env['liber.cloud.folder']), '_client',
                            lambda folder: FakeClient(blobs or self.blobs))

    def _wizard(self, books, parts='both', sftp_after=False):
        return self.env['metabrasil.files.wizard'].with_context(
            active_model='product.template', active_ids=books.ids,
        ).create({'parts': parts, 'sftp_after': sftp_after})

    def _run_queue(self):
        self.env['metabrasil.send'].with_context(
            metabrasil_no_commit=True)._cron_process_queue()

    def _generate(self, books, parts='both', blobs=None, sftp_after=False,
                  sftp=None):
        """Generate (queued at once), then let the queue work it."""
        with self._patch(blobs):
            action = self._wizard(books, parts, sftp_after).action_generate()
            send = self.env['metabrasil.send'].browse(action['res_id'])
            self.assertEqual(send.state, 'queued',
                             "the screen gets the send back at once")
            if sftp is not None:
                with patch.object(type(self.env['metabrasil.send']),
                                  '_sftp_open',
                                  lambda self_, config: (FakeSftp(), sftp)):
                    self._run_queue()
            else:
                self._run_queue()
        return send

    def _sftp_on(self):
        set_param = self.env['ir.config_parameter'].sudo().set_param
        for key, value in (('enabled', 'True'), ('host', 'sftp.test'),
                           ('port', '22022'), ('user', 'edlab'),
                           ('password', 'x')):
            set_param('liber_metabrasil_onix.sftp_' + key, value)

    # ---------------------------------------------------------------- #
    #  Checking
    # ---------------------------------------------------------------- #

    def test_ready_book_has_no_problem(self):
        self.assertEqual(self.book._metabrasil_send_problems(
            ['cover', 'body']), [])

    def test_missing_body_blocks(self):
        problems = self.other_book._metabrasil_send_problems(['body'])
        self.assertEqual(len(problems), 1)

    def test_cover_only_ignores_missing_body(self):
        self.other_book.metabrasil_cover_file_id = self._file(
            'NINFAS_CAPA.pdf', self.other_book)
        self.assertEqual(
            self.other_book._metabrasil_send_problems(['cover']), [])

    def test_no_isbn_blocks(self):
        self.book.barcode = False
        self.assertTrue(self.book._metabrasil_send_problems(['cover']))

    def test_ebook_blocks(self):
        self.ebook.barcode = '9788577150024'
        self.assertTrue(self.ebook._metabrasil_send_problems([]))

    def test_wizard_lists_ready_and_blocked(self):
        wizard = self._wizard(self.book | self.other_book)
        self.assertEqual((wizard.ready_count, wizard.blocked_count), (1, 1))
        blocked = wizard.line_ids.filtered('problem')
        self.assertEqual(blocked.product_tmpl_id, self.other_book)

    # ---------------------------------------------------------------- #
    #  Packing
    # ---------------------------------------------------------------- #

    def test_generate_packs_renamed_pdfs_and_logs(self):
        send = self._generate(self.book | self.other_book)
        self.assertEqual(send.state, 'generated')
        self.assertTrue(send.name.startswith('MB/'))
        archive = zipfile.ZipFile(io.BytesIO(
            base64.b64decode(send.attachment_id.datas)))
        self.assertEqual(sorted(archive.namelist()),
                         ['%s_CAPA.pdf' % ISBN, '%s_MIOLO.pdf' % ISBN])
        self.assertEqual(archive.read('%s_MIOLO.pdf' % ISBN), pdf('miolo'))
        # The blocked book is left out, not guessed.
        self.assertEqual(send.line_ids.product_tmpl_id, self.book)
        cover_line = send.line_ids.filtered(lambda l: l.part == 'cover')
        self.assertEqual(cover_line.source_name,
                         'AKUTAGAWA_RASHOMON_CAPA_2.pdf')
        self.assertEqual(cover_line.size, len(pdf('capa')))
        self.assertEqual(self.book.metabrasil_send_count, 1)

    def test_requester_is_told_in_the_inbox(self):
        send = self._generate(self.book)
        told = send.message_ids.filtered(
            lambda m: self.env.user.partner_id in m.partner_ids)
        self.assertTrue(told, "a note to whoever queued it")

    def test_body_only_packs_only_body(self):
        send = self._generate(self.book, parts='body')
        self.assertEqual(send.line_ids.mapped('remote_name'),
                         ['%s_MIOLO.pdf' % ISBN])

    def test_not_a_pdf_is_an_error_not_a_package(self):
        blobs = dict(self.blobs)
        blobs['AKUTAGAWA_RASHOMON_MIOLO.pdf'] = b'PK\x03\x04 not a pdf'
        send = self._generate(self.book, blobs=blobs)
        self.assertEqual(send.state, 'error')
        self.assertIn('MIOLO', send.error_message)
        self.assertFalse(send.attachment_id)
        with self.assertRaises(UserError):
            send.action_mark_sent()

    def test_retry_after_fixing(self):
        blobs = {'AKUTAGAWA_RASHOMON_CAPA_2.pdf': pdf('capa')}
        send = self._generate(self.book, blobs=blobs)
        self.assertEqual(send.state, 'error', "the body left the storage")
        send.action_retry()
        self.assertEqual(send.state, 'queued')
        with self._patch():
            self._run_queue()
        self.assertEqual(send.state, 'generated')
        self.assertFalse(send.error_message)

    def test_one_failure_does_not_stop_the_queue(self):
        with self._patch():
            first = self.env['metabrasil.send'].browse(
                self._wizard(self.book).action_generate()['res_id'])
            second = self.env['metabrasil.send'].browse(
                self._wizard(self.book, parts='cover')
                .action_generate()['res_id'])
        blobs = {'AKUTAGAWA_RASHOMON_CAPA_2.pdf': pdf('capa')}
        with self._patch(blobs):
            self._run_queue()
        self.assertEqual((first.state, second.state), ('error', 'generated'))

    def test_nothing_ready_refuses(self):
        with self._patch(), self.assertRaises(UserError):
            self._wizard(self.other_book).action_generate()

    def test_reader_without_folder_access_cannot_queue(self):
        """The folder gate holds as the person asks, before the queue."""
        self.folder.read_group_ids = self.env.ref('base.group_system')
        user = new_test_user(
            self.env, 'mb_send_no_shelf',
            groups='base.group_user,liber_metabrasil_onix.group_metabrasil_files,'
                   'product.group_product_manager')
        wizard = self._wizard(self.book).with_user(user)
        with self._patch(), self.assertRaises(AccessError):
            wizard.action_generate()
        self.assertFalse(self.env['metabrasil.send'].search([]))

    # ---------------------------------------------------------------- #
    #  Straight to SFTP, in the background
    # ---------------------------------------------------------------- #

    def test_sftp_in_background_uploads_each_pdf(self):
        self._sftp_on()
        fake = FakeSftp()
        send = self._generate(self.book, sftp_after=True, sftp=fake)
        self.assertEqual(sorted(fake.files),
                         ['%s_CAPA.pdf' % ISBN, '%s_MIOLO.pdf' % ISBN])
        self.assertEqual(fake.files['%s_MIOLO.pdf' % ISBN], pdf('miolo'))
        self.assertEqual(send.state, 'sent')
        self.assertFalse(send.attachment_id, "no .zip on this road")

    def test_sftp_box_ignored_when_sftp_off(self):
        send = self._generate(self.book, sftp_after=True)
        self.assertFalse(send.sftp_after)
        self.assertEqual(send.state, 'generated')

    def test_send_by_sftp_button_queues_a_package(self):
        send = self._generate(self.book)
        self._sftp_on()
        send.action_send_sftp()
        self.assertEqual(send.state, 'queued')
        fake = FakeSftp()
        with self._patch(), patch.object(
                type(self.env['metabrasil.send']), '_sftp_open',
                lambda self_, config: (FakeSftp(), fake)):
            self._run_queue()
        self.assertEqual(send.state, 'sent')
        self.assertEqual(len(fake.files), 2)

    # ---------------------------------------------------------------- #
    #  After packing
    # ---------------------------------------------------------------- #

    def test_mark_sent_once(self):
        send = self._generate(self.book)
        send.action_mark_sent()
        self.assertEqual(send.state, 'sent')
        self.assertTrue(send.sent_on)
        with self.assertRaises(UserError):
            send.action_mark_sent()

    def test_download_action(self):
        send = self._generate(self.book)
        self.assertIn('/web/content/%d' % send.attachment_id.id,
                      send.action_download()['url'])

    def test_pod_portal_link(self):
        """No return file: the errors are read in the POD portal."""
        for action in (self.book.action_open_metabrasil_pod(),
                       self.env['metabrasil.send'].action_open_pod()):
            self.assertEqual(action['type'], 'ir.actions.act_url')
            self.assertEqual(action['target'], 'new')
            self.assertEqual(action['url'],
                             'https://pod.metabrasil.com.br/repositories')

    def test_pod_portal_link_follows_parameter(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'liber_metabrasil_onix.pod_url', 'https://pod.example/x')
        self.assertEqual(self.book.action_open_metabrasil_pod()['url'],
                         'https://pod.example/x')
