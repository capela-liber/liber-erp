# -*- coding: utf-8 -*-
import base64
from datetime import date, datetime
from unittest.mock import patch
from xml.etree import ElementTree as ET

from odoo.exceptions import UserError, ValidationError
from odoo.tests import BaseCase, new_test_user, tagged

from ..services import onix_metabrasil as onix
from .common import MetabrasilFilesCase

ISBN = '9788577150000'
ISBN2 = '9788577150017'

BOOK = {
    'isbn': ISBN, 'title': 'Rashomon', 'subtitle': 'e outros contos',
    'contributors': [('A01', 'Akutagawa, Ryunosuke')], 'language': 'por',
    'product_form': 'BC', 'height': 210.0, 'width': 140.0, 'thickness': 12.5,
    'weight': 230.0, 'pages': 200, 'color_pages': 0, 'paper': 'polen_80',
    'marketplace': True, 'flap_cm': 8.0, 'publisher': 'Editora Exemplo',
    'publication_date': date(2026, 3, 1), 'price': 59.9,
}


def parse(xml):
    return ET.fromstring(xml)


def features(product):
    return {f.findtext('ProductFormFeatureValue'):
            f.findtext('ProductFormFeatureDescription')
            for f in product.iter('ProductFormFeature')}


@tagged('post_install', '-at_install')
class TestOnixBuilder(BaseCase):
    """The file itself, without a database."""

    def test_file_name_per_operation_and_day(self):
        day = date(2026, 12, 16)
        self.assertEqual(onix.file_name('metadata', day), 'ONIX_20261216.xml')
        self.assertEqual(onix.file_name('unavailable', day),
                         'UNAVAILABLE_20261216.xml')
        self.assertEqual(onix.file_name('cancel', day),
                         'CANCELLED_20261216.xml')

    def test_metadata_carries_the_customizations(self):
        root = parse(onix.build('metadata', [BOOK], 'Exemplo',
                                now=datetime(2026, 12, 16, 10, 0)))
        self.assertEqual(root.get('release'), '3.0')
        product = root.find('Product')
        self.assertEqual(product.findtext('NotificationType'), '03')
        self.assertEqual(product.findtext('ProductIdentifier/IDValue'), ISBN)
        measures = {m.findtext('MeasureTypeCode'):
                    (m.findtext('Measurement'), m.findtext('MeasureUnitCode'))
                    for m in product.iter('Measure')}
        self.assertEqual(measures, {'01': ('210', 'mm'), '02': ('140', 'mm'),
                                    '03': ('12.5', 'mm'), '08': ('230', 'gr')})
        # Meta Brasil's custom ONIX: no grouping blocks, all under <Product>
        self.assertIsNone(product.find('DescriptiveDetail'))
        self.assertIsNone(product.find('PublishingDetail'))
        self.assertEqual(product.findtext('ContentPaperType'), 'Polen 80g')
        self.assertEqual(product.findtext('NumberOfPages'), '200')
        self.assertEqual(product.findtext('Illustrations/IllustrationType'),
                         '01')
        self.assertEqual(features(product), {'PublicarMarketPlace': 'S'})
        self.assertEqual(len(product.findall('ProductFormFeature')), 1)
        self.assertEqual(len(product.findall('Measure')), 4)
        self.assertEqual(product.findtext('Title/TitleType'), '01')
        self.assertEqual(product.findtext('Title/TitleText'), 'Rashomon')
        self.assertEqual(product.findtext('Title/Subtitle'), 'e outros contos')
        self.assertIsNone(product.find('TitleDetail'))
        self.assertEqual(product.findtext('Contributor/PersonName'),
                         'Akutagawa, Ryunosuke')
        self.assertIsNone(product.find('.//PersonNameInverted'))
        self.assertEqual(product.findtext('Publisher/PublisherName'),
                         'Editora Exemplo')
        self.assertEqual(product.findtext('PublicationDate'), '20260301')
        self.assertIsNone(product.find('.//PublishingDate'))
        self.assertEqual(product.findtext('CoverImageLink'),
                         '%s_CAPA.pdf' % ISBN)
        self.assertEqual(product.findtext('MediaFileLink'),
                         '%s_MIOLO.pdf' % ISBN)
        self.assertEqual(product.findtext('.//PriceAmount'), '59.9')

    def test_marketplace_unchecked_is_an_explicit_n(self):
        """Omitted, Meta Brasil reads S: unchecking must say N."""
        root = parse(onix.build('metadata', [dict(BOOK, marketplace=False)],
                                'Exemplo'))
        self.assertEqual(features(root.find('Product'))['PublicarMarketPlace'],
                         'N')

    def test_color_pages_split_and_add_up(self):
        root = parse(onix.build('metadata', [dict(BOOK, color_pages=16)],
                                'Exemplo'))
        product = root.find('Product')
        found = features(product)
        self.assertEqual((found['PAGINASPB'], found['PAGINASCOR']),
                         ('184', '16'))
        self.assertEqual(int(found['PAGINASPB']) + int(found['PAGINASCOR']),
                         int(product.findtext('.//NumberOfPages')))
        self.assertEqual(product.findtext('.//IllustrationType'), '02')

    def test_flap_not_written_until_metabrasil_gives_the_tag(self):
        xml = onix.build('metadata', [BOOK], 'Exemplo')
        self.assertNotIn(b'relha', xml)
        self.assertNotIn(b'>8<', xml)

    def test_cancel_carries_only_identity(self):
        root = parse(onix.build('cancel', [{'isbn': ISBN}, {'isbn': ISBN2}],
                                'Exemplo'))
        products = root.findall('Product')
        self.assertEqual([p.findtext('RecordReference') for p in products],
                         [ISBN, ISBN2])
        self.assertEqual(products[0].findtext('NotificationType'), '05')
        self.assertIsNone(products[0].find('DescriptiveDetail'))

    def test_unknown_operation_refused(self):
        with self.assertRaises(ValueError):
            onix.build('delete_everything', [], 'Exemplo')

    def test_paper_from_free_text(self):
        self.assertEqual(onix.paper_from_text('Pólen Soft 80'), 'polen_80')
        self.assertEqual(onix.paper_from_text('offset 90g'), 'offset_90')
        self.assertEqual(onix.paper_from_text('Couchê fosco 150 g'),
                         'couche_fosco_150')
        self.assertFalse(onix.paper_from_text('Offset 100'),
                         "100g is not in Meta Brasil's list")
        self.assertFalse(onix.paper_from_text('Couchê 115'),
                         "brilho or fosco? not a guess")
        self.assertFalse(onix.paper_from_text(False))

    def test_number_uses_decimal_point(self):
        self.assertEqual(onix.number(23.0), '23')
        self.assertEqual(onix.number(7.5), '7.5')


class FakeSftp:
    def __init__(self):
        self.files = {}
        self.closed = False

    def putfo(self, handle, name):
        self.files[name] = handle.read()

    def close(self):
        self.closed = True


@tagged('post_install', '-at_install')
class TestMetabrasilOnix(MetabrasilFilesCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cover = cls._file('RASHOMON_CAPA.pdf')
        body = cls._file('RASHOMON_MIOLO.pdf')
        vals = {
            'barcode': ISBN, 'metabooks_book_title': 'Rashomon',
            'metabooks_height': 210, 'metabooks_width': 140,
            'metabooks_thickness': 12, 'metabooks_weight': 230,
            'metabooks_page_count': 200, 'list_price': 59.9,
            'print_body_paper': 'Pólen Soft 80',
            'metabrasil_cover_file_id': cover.id,
            'metabrasil_body_file_id': body.id,
        }
        cls.book.write(vals)
        cls.other_book.barcode = ISBN2

    def _wizard(self, books, operation):
        return self.env['metabrasil.onix.wizard'].with_context(
            active_model='product.template', active_ids=books.ids,
            default_operation=operation).create({})

    def _xml(self, send):
        return parse(base64.b64decode(send.attachment_id.datas))

    # ---------------------------------------------------------------- #

    def test_paper_suggested_from_print_quote(self):
        self.assertEqual(self.book.metabrasil_paper, 'polen_80')

    def test_paper_choice_not_overwritten(self):
        self.book.metabrasil_paper = 'offset_90'
        self.book.print_body_paper = 'Pólen Soft 80 (reimpressão)'
        self.assertEqual(self.book.metabrasil_paper, 'offset_90')

    def test_color_pages_cannot_exceed_pages(self):
        with self.assertRaises(ValidationError):
            self.book.metabrasil_color_pages = 201

    def test_ready_book_has_no_problem(self):
        self.assertEqual(self.book._metabrasil_onix_problems('metadata'), [])

    def test_metadata_blocks_what_is_missing(self):
        problems = self.other_book._metabrasil_onix_problems('metadata')
        self.assertTrue(problems)
        self.assertTrue(any('height' in p or 'altura' in p for p in problems))

    def test_cancel_needs_only_the_isbn(self):
        self.assertEqual(
            self.other_book._metabrasil_onix_problems('cancel'), [])
        self.other_book.barcode = False
        self.assertTrue(self.other_book._metabrasil_onix_problems('cancel'))

    def test_ebook_never_goes(self):
        self.ebook.barcode = '9788577150024'
        self.assertTrue(self.ebook._metabrasil_onix_problems('cancel'))

    def test_generate_metadata_leaves_blocked_out(self):
        wizard = self._wizard(self.book | self.other_book, 'metadata')
        self.assertEqual((wizard.ready_count, wizard.blocked_count), (1, 1))
        action = wizard.action_generate()
        send = self.env['metabrasil.send'].browse(action['res_id'])
        self.assertEqual(send.kind, 'metadata')
        self.assertTrue(send.filename.startswith('ONIX_'))
        self.assertEqual(send.line_ids.product_tmpl_id, self.book)
        product = self._xml(send).find('Product')
        self.assertEqual(product.findtext('RecordReference'), ISBN)
        self.assertEqual(features(product)['PublicarMarketPlace'], 'N',
                         "box unchecked: N, said out loud")

    def test_same_day_gathers_into_one_file(self):
        first = self.env['metabrasil.send']._create_onix(
            'cancel', self.book)
        second = self.env['metabrasil.send']._create_onix(
            'cancel', self.other_book)
        self.assertEqual(first.state, 'replaced')
        self.assertEqual(second.filename, first.filename)
        self.assertEqual(second.line_ids.product_tmpl_id,
                         self.book | self.other_book)
        isbns = {p.findtext('RecordReference')
                 for p in self._xml(second).findall('Product')}
        self.assertEqual(isbns, {ISBN, ISBN2})
        with self.assertRaises(UserError):
            first.action_mark_sent()

    def test_other_operation_is_another_file(self):
        cancel = self.env['metabrasil.send']._create_onix('cancel', self.book)
        meta = self.env['metabrasil.send']._create_onix('metadata', self.book)
        self.assertEqual(cancel.state, 'generated')
        self.assertNotEqual(cancel.filename, meta.filename)

    def test_mark_sent_moves_the_situation(self):
        self.book.metabrasil_marketplace = True
        cancel = self.env['metabrasil.send']._create_onix('cancel', self.book)
        self.assertFalse(self.book.metabrasil_state,
                         "generating is not telling Meta Brasil")
        cancel.action_mark_sent()
        self.assertEqual(self.book.metabrasil_state, 'cancelled')
        self.assertFalse(self.book.metabrasil_marketplace,
                         "a cancelled book leaves the marketplaces")
        meta = self.env['metabrasil.send']._create_onix('metadata', self.book)
        meta.action_mark_sent()
        self.assertEqual(self.book.metabrasil_state, 'active',
                         "sending the metadata again reactivates")

    def test_unavailable_state(self):
        send = self.env['metabrasil.send']._create_onix(
            'unavailable', self.book)
        send.action_mark_sent()
        self.assertEqual(self.book.metabrasil_state, 'unavailable')

    # ---------------------------------------------------------------- #
    #  SFTP
    # ---------------------------------------------------------------- #

    def _sftp_on(self, enabled='True'):
        set_param = self.env['ir.config_parameter'].sudo().set_param
        for key, value in (('enabled', enabled), ('host', 'sftp.test'),
                           ('port', '22022'), ('user', 'editora'),
                           ('password', 'x')):
            set_param('liber_metabrasil_onix.sftp_' + key, value)

    def test_sftp_off_by_default(self):
        send = self.env['metabrasil.send']._create_onix('cancel', self.book)
        self.assertFalse(send.sftp_ready)
        with self.assertRaises(UserError):
            send.action_send_sftp()
        self._sftp_on(enabled='False')
        self.assertFalse(self.env['metabrasil.send']._sftp_config(),
                         "configured but not switched on: still off")

    def test_sftp_puts_the_xml_at_the_root_and_marks_sent(self):
        self._sftp_on()
        send = self.env['metabrasil.send']._create_onix('cancel', self.book)
        fake = FakeSftp()
        with patch.object(type(self.env['metabrasil.send']), '_sftp_open',
                          lambda self_, config: (FakeSftp(), fake)):
            send.action_send_sftp()
        self.assertEqual(list(fake.files), [send.filename])
        self.assertIn(ISBN.encode(), fake.files[send.filename])
        self.assertTrue(fake.closed)
        self.assertEqual(send.state, 'sent')
        self.assertEqual(self.book.metabrasil_state, 'cancelled')

    def test_sftp_failure_keeps_send_generated(self):
        self._sftp_on()
        send = self.env['metabrasil.send']._create_onix('cancel', self.book)

        class Broken(FakeSftp):
            def putfo(self, handle, name):
                raise OSError('connection reset')

        with patch.object(type(self.env['metabrasil.send']), '_sftp_open',
                          lambda self_, config: (FakeSftp(), Broken())), \
                self.assertRaises(UserError):
            send.action_send_sftp()
        self.assertEqual(send.state, 'generated')
        self.assertFalse(self.book.metabrasil_state)

    # ---------------------------------------------------------------- #
    #  The gear menu
    # ---------------------------------------------------------------- #

    def test_gear_menu_has_one_metabrasil_block(self):
        """Every Meta Brasil entry together, in this order (Jorge,
        16/12/2026), and the windows themselves out of the menu."""
        user = new_test_user(
            self.env, 'mb_gear_menu',
            groups='base.group_user,liber_metabrasil_onix.group_metabrasil_files')
        actions = self.env['ir.actions.actions'].with_user(user).get_bindings(
            'product.template')['action']
        ids = [a['id'] for a in actions]
        block = [self.env.ref('liber_metabrasil_onix.' + x).id for x in (
            'menu_action_metabrasil_files', 'menu_action_metabrasil_metadata',
            'menu_action_metabrasil_reactivate',
            'menu_action_metabrasil_unavailable',
            'menu_action_metabrasil_cancel',
            'action_metabrasil_autofill_files')]
        block.append(self.env.ref(
            'liber_metabrasil.action_metabrasil_refresh_prices').id)
        start = ids.index(block[0])
        self.assertEqual(ids[start:start + len(block)], block)
        for window in ('action_metabrasil_files_wizard',
                       'action_metabrasil_onix_cancel'):
            self.assertNotIn(
                self.env.ref('liber_metabrasil_onix.' + window).id, ids)

    def test_menu_entry_opens_window_for_selection(self):
        action = (self.book | self.other_book)._metabrasil_wizard_action(
            'liber_metabrasil_onix.action_metabrasil_onix_cancel', 'cancel')
        self.assertEqual(action['res_model'], 'metabrasil.onix.wizard')
        self.assertEqual(action['context']['active_ids'],
                         (self.book | self.other_book).ids)
        wizard = self.env['metabrasil.onix.wizard'].with_context(
            action['context']).create({})
        self.assertEqual(wizard.operation, 'cancel')
        self.assertEqual(len(wizard.line_ids), 2)

    def test_renamed_entry_migration_rewrites_portuguese(self):
        """The rename did not reach the stored pt_BR name on update; the
        migration writes it, so the entry joins the block in Portuguese."""
        import importlib.util
        from odoo.modules.module import get_module_path
        if not self.env['res.lang']._lang_get('pt_BR'):
            self.skipTest("pt_BR not installed")
        action = self.env.ref('liber_metabrasil_onix.action_metabrasil_autofill_files')
        action.with_context(lang='pt_BR').name = \
            'Preencher arquivos Meta Brasil (só sem dúvida)'
        path = get_module_path('liber_metabrasil_onix') + \
            '/migrations/19.0.0.4.1/post-migration.py'
        spec = importlib.util.spec_from_file_location('mb_mig_041', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, '19.0.0.4.0')
        self.env.invalidate_all()
        self.assertEqual(action.with_context(lang='pt_BR').name,
                         'Meta Brasil: preencher capa e miolo (só sem dúvida)')

    # ---------------------------------------------------------------- #
    #  Settings > Meta Brasil > SFTP
    # ---------------------------------------------------------------- #

    def _settings(self, **vals):
        base = {'metabrasil_sftp_host': 'sftp.test',
                'metabrasil_sftp_port': 22022,
                'metabrasil_sftp_user': 'editora',
                'metabrasil_sftp_password': 'x'}
        base.update(vals)
        return self.env['res.config.settings'].create(base)

    def test_settings_box_switches_sftp(self):
        self._settings(metabrasil_sftp_enabled=True).execute()
        config = self.env['metabrasil.send']._sftp_config()
        self.assertEqual((config['host'], config['port'], config['user']),
                         ('sftp.test', 22022, 'editora'))
        send = self.env['metabrasil.send']._create_onix('cancel', self.book)
        self.assertTrue(send.sftp_ready)
        self._settings(metabrasil_sftp_enabled=False).execute()
        self.assertFalse(self.env['metabrasil.send']._sftp_config())

    def test_settings_test_button_lists_folder(self):
        fake = FakeSftp()
        fake.listdir = lambda path: ['API', 'ArquivosComErro']
        with patch.object(type(self.env['metabrasil.send']), '_sftp_open',
                          lambda self_, config: (FakeSftp(), fake)):
            action = self._settings().action_metabrasil_sftp_test()
        self.assertIn('ArquivosComErro', action['params']['message'])
        self.assertTrue(fake.closed)

    def test_settings_test_button_needs_all_fields(self):
        with self.assertRaises(UserError):
            self._settings(metabrasil_sftp_password=False) \
                .action_metabrasil_sftp_test()

    def test_connection_failure_is_a_clear_message(self):
        import sys
        import types
        fake_paramiko = types.SimpleNamespace(
            Transport=lambda addr: (_ for _ in ()).throw(
                OSError('Name or service not known')))
        with patch.dict(sys.modules, {'paramiko': fake_paramiko}), \
                self.assertRaises(UserError) as caught:
            self.env['metabrasil.send']._sftp_open(
                {'host': 'nowhere', 'port': 22, 'user': 'u', 'password': 'p'})
        self.assertIn('nowhere', str(caught.exception))

    def test_metabrasil_has_its_own_app(self):
        """Meta Brasil > Envios / Livros / Configuração (Jorge, 16/12/2026)."""
        root = self.env.ref('liber_metabrasil_onix.menu_metabrasil_root')
        self.assertFalse(root.parent_id, "an app of its own, at the top")
        self.assertTrue(root.web_icon)
        children = root.child_id.sorted('sequence')
        self.assertEqual(
            children.mapped(lambda m: m.get_external_id()[m.id]),
            ['liber_metabrasil_onix.menu_metabrasil_send',
             'liber_metabrasil_onix.menu_metabrasil_books',
             'liber_metabrasil_onix.menu_metabrasil_config'])
        books = self.env.ref('liber_metabrasil_onix.action_metabrasil_books')
        found = self.env['product.template'].search(eval(books.domain))
        self.assertIn(self.book, found)
        self.assertNotIn(self.ebook, found)
