# -*- coding: utf-8 -*-
"""Screen proof: a contracts USER (not admin -- admin passes everything and
proves nothing about the profile) sees a counter sale in Royalty Debts."""
from odoo.tests import HttpCase, tagged

from .common import PosRoyaltyMixin

LOGIN = "da_balcao_tour"


@tagged("post_install", "-at_install", "copyright_pos")
class TestPosRoyaltyTour(PosRoyaltyMixin, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_pos_royalty()
        cls._pos_sale(3)
        cls.royalty._book_royalties_from_invoices(cls.env["account.move"])
        cls.env["res.users"].create({
            "name": "Balcão DA (tour)",
            "login": LOGIN,
            "password": LOGIN,
            "lang": "en_US",
            "group_ids": [(6, 0, [
                cls.env.ref("base.group_user").id,
                cls.env.ref("liber_copyright_contracts.group_contract_user").id,
            ])],
        })

    def test_contract_user_sees_counter_sale_in_debts(self):
        self.start_tour(
            "/odoo/action-liber_copyright_contracts_analytics.action_edlab_royalty_debts",
            "pos_royalty_debts_tour", login=LOGIN)
