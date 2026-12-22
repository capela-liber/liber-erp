# -*- coding: utf-8 -*-
"""Quem fala com a Meta Brasil (18/12/2026).

A régua: o Editorial é o único que lida com ARQUIVOS (capa, miolo, o pacote de
PDFs), desde o Assistente; Marketing e Editorial lidam com METADADOS (os XML
de metadados, reativar, indisponível, cancelar). Antes, tudo abria para
"Arquivos na nuvem: Usuário" -- o Marketing ficava de fora e o Jurídico, que
administra a pasta do contrato, ficava dentro.
"""
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import MetabrasilFilesCase

FILES = 'liber_metabrasil_onix.group_metabrasil_files'
META = 'liber_metabrasil_onix.group_metabrasil_metadata'


@tagged('post_install', '-at_install')
class TestMetabrasilRoles(MetabrasilFilesCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cover = cls._file('RASHOMON_CAPA.pdf')
        cls.marketing = new_test_user(
            cls.env, 'mb_role_marketing',
            groups='base.group_user,product.group_product_manager,' + META)
        cls.editorial = new_test_user(
            cls.env, 'mb_role_editorial',
            groups='base.group_user,product.group_product_manager,' + FILES)

    def _papel(self, login, xmlid):
        if not self.env.ref(xmlid, raise_if_not_found=False):
            self.skipTest('liber_roles não instalado')
        return new_test_user(self.env, login, groups=xmlid)

    # --- a ponte com o liber_roles ------------------------------------ #

    def test_editorial_assistente_envia_arquivos(self):
        user = self._papel('mb_ed_assist', 'liber_roles.group_editorial_assistente')
        self.assertTrue(user.has_group(FILES))

    def test_marketing_so_metadados(self):
        for nivel in ('assistente', 'gerente'):
            user = self._papel('mb_mkt_%s' % nivel,
                               'liber_roles.group_marketing_%s' % nivel)
            self.assertTrue(user.has_group(META), nivel)
            self.assertFalse(user.has_group(FILES), nivel)

    def test_juridico_com_a_pasta_nao_entra_na_meta_brasil(self):
        """O Jurídico/Gerente administra o Dropbox e o Drive (o contrato
        assinado mora lá); isso já não abre a Meta Brasil."""
        user = self._papel('mb_jur', 'liber_roles.group_juridico_gerente')
        self.assertTrue(user.has_group('liber_cloud_files.group_liber_cloud_user'))
        self.assertFalse(user.has_group(META))

    def test_direcao_alcanca_tudo(self):
        user = self._papel('mb_dir', 'liber_roles.group_direcao')
        self.assertTrue(user.has_group(FILES))

    # --- a trava ------------------------------------------------------ #

    def test_metadados_nao_escolhe_capa(self):
        with self.assertRaises(AccessError):
            self.book.with_user(self.marketing).write(
                {'metabrasil_cover_file_id': self.cover.id})
        # o resto da ficha continua dele
        self.book.with_user(self.marketing).write({'name': 'Rashomon (2a ed.)'})

    def test_arquivos_escolhe_capa(self):
        self.book.with_user(self.editorial).write(
            {'metabrasil_cover_file_id': self.cover.id})
        self.assertEqual(self.book.metabrasil_cover_file_id, self.cover)

    def test_metadados_nao_cria_envio_de_arquivos(self):
        Send = self.env['metabrasil.send'].with_user(self.marketing)
        with self.assertRaises(AccessError):
            Send.create({'kind': 'files'})
        send = Send.create({'kind': 'metadata'})
        self.assertEqual(send.kind, 'metadata')

    def test_metadados_nao_mexe_no_envio_de_arquivos(self):
        send = self.env['metabrasil.send'].create({'kind': 'files'})
        with self.assertRaises(AccessError):
            send.with_user(self.marketing).action_cancel()
        send.with_user(self.editorial).action_cancel()
        self.assertEqual(send.state, 'cancel')

    def test_menu_de_acoes_por_grupo(self):
        def bindings(user):
            actions = self.env['ir.actions.actions'].with_user(user).get_bindings(
                'product.template')['action']
            return {a['id'] for a in actions}
        files = self.env.ref('liber_metabrasil_onix.menu_action_metabrasil_files').id
        meta = self.env.ref('liber_metabrasil_onix.menu_action_metabrasil_metadata').id
        self.assertIn(meta, bindings(self.marketing))
        self.assertNotIn(files, bindings(self.marketing))
        self.assertIn(files, bindings(self.editorial))
