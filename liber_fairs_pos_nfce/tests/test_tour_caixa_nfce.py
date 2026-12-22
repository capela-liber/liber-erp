# -*- coding: utf-8 -*-
"""A ficha da feira com a NFC-e, na tela, com o perfil de quem monta a feira.

Não é o admin: admin passa em tudo e não prova nada sobre o perfil. A ficha
ganhou um campo e o caixa nasce por um botão dela -- é a tela que diz se
quem opera feira enxerga a marca e consegue abrir o caixa com ela.
"""
from odoo.tests import HttpCase, tagged

from .common import FeiraComCupomMixin

LOGIN = 'tour_cupom_feira'


@tagged('post_install', '-at_install', 'liber_fairs_pos_nfce_tour')
class TestTourCaixaNfce(FeiraComCupomMixin, HttpCase):

    def test_o_caixa_nasce_com_nfce_na_tela(self):
        type(self)._preparar_empresa()
        self.company.fair_nfce_enabled = True
        fair = self._feira_na_praca()
        self.env['res.partner'].create({'name': 'Clara do Cupom'})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Feira do Cupom (tour)',
            'login': LOGIN, 'password': LOGIN, 'lang': 'en_US',
            'company_id': self.company.id,
            'company_ids': [(6, 0, [self.company.id])],
            'group_ids': [
                (4, self.env.ref('liber_fairs.group_fair_manager').id),
                (4, self.env.ref('point_of_sale.group_pos_user').id),
            ]})

        self.start_tour('/odoo', 'fair_nfce_register_tour', login=LOGIN)

        fair.invalidate_recordset()
        caixa = fair.with_context(active_test=False).pos_config_ids
        self.assertEqual(len(caixa), 1, "o caixa tinha de nascer na tela")
        self.assertIn('Clara', caixa.name)
        self.assertTrue(caixa.nfce_enabled,
                        "e nascer emitindo NFC-e, sem ninguém marcar")
