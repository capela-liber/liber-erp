# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestImportJobPublisher(TransactionCase):
    """The import list shows the publisher's name next to its MVB ID."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Job = cls.env["metabooks.import.job"]
        cls.Vendor = cls.env["vendor.metabooks.ids"]
        cls.partner = cls.env["res.partner"].create({"name": "Editora Teste"})
        cls.Vendor.create({"metabooks_editor_id": "BRTEST0001",
                           "partner_id": cls.partner.id})
        cls.Vendor.create({"metabooks_editor_id": "BRTEST0002",
                           "brand": "Selo Sem Parceiro"})

    def test_partner_name(self):
        job = self.Job.create({"mvb_id": "BRTEST0001"})
        self.assertEqual(job.publisher_name, "Editora Teste")

    def test_brand_when_no_partner(self):
        job = self.Job.create({"mvb_id": "BRTEST0002"})
        self.assertEqual(job.publisher_name, "Selo Sem Parceiro")

    def test_unknown_mvb_id(self):
        job = self.Job.create({"mvb_id": "BRTEST9999"})
        self.assertFalse(job.publisher_name)

    def test_recomputes_when_mvb_id_changes(self):
        job = self.Job.create({"mvb_id": "BRTEST9999"})
        job.mvb_id = " BRTEST0001 "
        self.assertEqual(job.publisher_name, "Editora Teste")
