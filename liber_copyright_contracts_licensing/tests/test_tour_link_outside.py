# -*- coding: utf-8 -*-
"""Tour do "Localizar", como GERENTE de contratos com Faturamento: do
contrato acha a fatura avulsa, vincula e a parte do autor entra."""
from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from .common import LicensingCommon

LOGIN = "localizar_licenca_tour"


@tagged("post_install", "-at_install", "copyright_licensing")
class TestLinkOutsideTour(LicensingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_licensing()
        service = cls.env["product.product"].create({
            "name": "Cessão de direitos (avulsa)", "type": "service"})
        cls.move = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.licensee.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": service.id, "name": "Cessão avulsa de tour",
                "quantity": 1, "price_unit": 500.0, "tax_ids": [Command.clear()]})],
        })
        cls.move.action_post()
        cls.env["res.users"].create({
            "name": "Gerente do tour", "login": LOGIN, "password": LOGIN,
            "lang": "en_US",
            "group_ids": [
                Command.link(cls.env.ref("base.group_user").id),
                Command.link(cls.env.ref("liber_copyright_contracts.group_contract_manager").id),
                Command.link(cls.env.ref("account.group_account_invoice").id),
            ],
        })

    def test_manager_locates_and_links(self):
        self.start_tour(
            "/odoo/action-liber_copyright_contracts.action_edlab_contract/"
            f"{self.contract.id}",
            "copyright_license_locate_tour", login=LOGIN)
        self.assertEqual(self.move.edlab_license_contract_id, self.contract)
        self.assertEqual(self.move.invoice_line_ids.edlab_license_work_id, self.book)
