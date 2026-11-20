# -*- coding: utf-8 -*-
"""O tour do Jurídico no Sign: a porta, pela tela de verdade.

O `test_acesso_sign.py` prova o grupo no ORM. Este prova o caminho, logado
como Jurídico/Assistente (não admin: admin passa em tudo e não prova nada):
o app de modelos abre, o modelo abre no formulário, e a configuração de
papéis -- que só o Administrador do Sign vê -- também abre.
"""
import base64

from odoo.tests import HttpCase, tagged
from odoo.tools import misc

LOGIN = 'juridico_sign_tour'


@tagged('post_install', '-at_install', 'liber_sign_tour')
class TestJuridicoSignTour(HttpCase):

    def test_juridico_sign_tour(self):
        company = self.env.company
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Jurídico do Tour',
            'login': LOGIN,
            'password': LOGIN,
            'lang': 'en_US',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'group_ids': [(4, self.env.ref(
                'liber_roles.group_juridico_assistente').id)],
        })
        with open(misc.file_path('sign_oca/tests/empty.pdf'), 'rb') as f:
            pdf = base64.b64encode(f.read())
        self.env['sign.oca.template'].create({
            'name': 'Contrato do Tour', 'data': pdf, 'filename': 'contrato.pdf'})
        self.start_tour('/odoo', 'liber_juridico_sign_tour', login=LOGIN)
