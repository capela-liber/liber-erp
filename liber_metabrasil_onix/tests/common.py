# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase


class MetabrasilFilesCase(TransactionCase):
    """A shelf with a book, its contract, its cover and its body."""

    @classmethod
    def _any_provider(cls, env):
        values = env['liber.cloud.folder']._fields['provider'].get_values(env)
        return values[0] if values else None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls._any_provider(cls.env)
        if not cls.provider:
            cls.skipTest(cls, "no cloud provider installed to hold files")
        cls.folder = cls.env['liber.cloud.folder'].create({
            'name': 'Shelf', 'provider': cls.provider,
            'path': '/metabrasil-test', 'external_id': 'editora/test',
        })
        Type = cls.env['metabooks.book.type']
        cls.pbook = Type.search([('name', '=', 'pbook')], limit=1) \
            or Type.create({'name': 'pbook'})
        cls.ebook_type = Type.search([('name', '=', 'ebook')], limit=1) \
            or Type.create({'name': 'ebook'})
        cls.book = cls.env['product.template'].create({
            'name': 'Rashomon', 'type': 'consu',
            'metabooks_product_type': cls.pbook.id})
        cls.other_book = cls.env['product.template'].create({
            'name': 'Ninfas', 'type': 'consu',
            'metabooks_product_type': cls.pbook.id})
        cls.ebook = cls.env['product.template'].create({
            'name': 'Rashomon (e-book)', 'type': 'consu',
            'metabooks_product_type': cls.ebook_type.id})
        cls.service = cls.env['product.template'].create({
            'name': 'Revisão', 'type': 'service'})

    @classmethod
    def _at_metabrasil(cls, product):
        """What the price sweep does to a book the printer quotes."""
        product.write({
            'metabrasil_price_check_date': '2026-12-01 10:00:00',
            'product_tag_ids': [(4, product._metabrasil_pod_tag().id)],
        })

    @classmethod
    def _file(cls, name, product=None):
        return cls.env['liber.cloud.file'].create({
            'folder_id': cls.folder.id, 'name': name,
            'path': '/metabrasil-test/%s' % name,
            'product_tmpl_id': (product or cls.book).id,
        })
