# -*- coding: utf-8 -*-
"""Quem entra no Sign: o Jurídico, pleno; os outros departamentos, não."""
import base64

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import misc


@tagged('post_install', '-at_install')
class TestAcessoSign(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(misc.file_path('sign_oca/tests/empty.pdf'), 'rb') as f:
            cls.pdf = base64.b64encode(f.read())
        cls.Users = cls.env['res.users'].with_context(no_reset_password=True)

    def _usuario(self, chave):
        return self.Users.create({
            'name': 'Sign %s' % chave,
            'login': 'sign_%s' % chave,
            'group_ids': [(6, 0, [self.env.ref('liber_roles.group_%s' % chave).id])],
        })

    def test_o_juridico_e_administrador_do_sign_nos_dois_niveis(self):
        for chave in ('juridico_assistente', 'juridico_gerente'):
            u = self._usuario(chave)
            self.assertTrue(u.has_group('sign_oca.sign_oca_group_admin'), chave)
            self.assertTrue(u.has_group('sign_oca.sign_oca_group_manager'), chave)

    def test_a_direcao_herda_pelo_juridico(self):
        self.assertTrue(self._usuario('direcao').has_group(
            'sign_oca.sign_oca_group_admin'))

    def test_o_juridico_cria_modelo_e_configura_papel(self):
        u = self._usuario('juridico_assistente')
        modelo = self.env['sign.oca.template'].with_user(u).create({
            'name': 'Contrato de edição', 'data': self.pdf})
        self.assertEqual(modelo.create_uid, u)
        papel = self.env['sign.oca.role'].with_user(u).create({'name': 'Autor'})
        self.assertTrue(papel.exists())

    def test_os_outros_departamentos_nao_entram(self):
        for chave in ('comercial_gerente', 'editorial_gerente',
                      'financeiro_gerente', 'logistica_gerente',
                      'marketing_gerente'):
            u = self._usuario(chave)
            self.assertFalse(u.has_group('sign_oca.sign_oca_group_user'), chave)
            with self.assertRaises(AccessError, msg=chave):
                self.env['sign.oca.template'].with_user(u).search_count([])

    def test_o_grupo_nao_vaza_para_o_usuario_interno_comum(self):
        u = self.Users.create({
            'name': 'Interno', 'login': 'sign_interno',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        self.assertFalse(u.has_group('sign_oca.sign_oca_group_user'))
