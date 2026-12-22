# -*- coding: utf-8 -*-
"""O Jurídico/Gerente funde fichas duplicadas mesmo com e-mails diferentes.

O Gerente do Jurídico precisava fundir contatos e batia na
trava do core -- "só o Administrador pode fundir contatos com e-mails
diferentes". O que se segura aqui é o tamanho da exceção: ela vale para quem
tem `group_fundir_contatos`, não para todo Gerente, e pula SÓ a checagem do
e-mail -- o limite de 3 fichas por vez continua.
"""
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_roles')
class TestFundirContatos(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        company = cls.env.company

        def _usuario(login, funcao):
            return Users.create({
                'name': login, 'login': login,
                'company_id': company.id, 'company_ids': [(6, 0, [company.id])],
                'group_ids': [(4, cls.env.ref('liber_roles.%s' % funcao).id)],
            })

        cls.juridico = _usuario('fundir.juridico@liber.test',
                                'group_juridico_gerente')
        cls.direcao = _usuario('fundir.direcao@liber.test', 'group_direcao')
        cls.marketing = _usuario('fundir.marketing@liber.test',
                                 'group_marketing_gerente')

    def _duplicatas(self, n=2):
        Partner = self.env['res.partner']
        fichas = Partner.create({'name': 'Autora Duplicada',
                                 'email': 'autora@exemplo.test'})
        for i in range(1, n):
            # a segunda ficha, sem e-mail, é a duplicata de sempre
            fichas |= Partner.create({'name': 'Autora Duplicada %s' % i})
        return fichas

    def _fundir(self, usuario, fichas):
        Wizard = self.env['base.partner.merge.automatic.wizard'].with_user(usuario)
        wizard = Wizard.with_context(active_model='res.partner',
                                     active_ids=fichas.ids).create({})
        wizard.write({'partner_ids': [(6, 0, fichas.ids)],
                      'dst_partner_id': fichas[0].id})
        wizard.action_merge()

    def test_o_grupo_vem_com_o_juridico_gerente_e_com_a_direcao(self):
        for usuario in (self.juridico, self.direcao):
            self.assertTrue(usuario.has_group('liber_roles.group_fundir_contatos'))
            self.assertTrue(usuario.has_group('base.group_partner_manager'))
        self.assertFalse(
            self.marketing.has_group('liber_roles.group_fundir_contatos'))

    def test_juridico_funde_fichas_com_emails_diferentes(self):
        fichas = self._duplicatas()
        destino, origem = fichas[0], fichas[1]
        self._fundir(self.juridico, fichas)
        self.assertTrue(destino.exists())
        self.assertFalse(origem.exists())

    def test_outro_gerente_continua_barrado_pelo_email(self):
        fichas = self._duplicatas()
        with self.assertRaisesRegex(UserError, 'Administrator'):
            self._fundir(self.marketing, fichas)

    def test_o_limite_de_tres_fichas_continua(self):
        fichas = self._duplicatas(4)
        with self.assertRaisesRegex(UserError, '3'):
            self._fundir(self.juridico, fichas)
