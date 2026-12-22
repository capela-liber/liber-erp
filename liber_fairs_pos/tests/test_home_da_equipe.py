# -*- coding: utf-8 -*-
"""A home de quem só trabalha a feira mostra os aplicativos da praça.

O menu de teste aqui é o "aplicativo qualquer" da casa: sem grupo, aberto a
todo usuário interno, exatamente como Contatos, Painéis ou Despesas no banco
de verdade. A equipe de feira não o vê; quem da casa tem outro papel, vê.
"""
from datetime import date, timedelta

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestHomeDaEquipe(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        acao = cls.env['ir.actions.client'].create(
            {'name': 'App da casa', 'tag': 'reload'})
        cls.app_da_casa = cls.env['ir.ui.menu'].create(
            {'name': 'App da casa', 'action': 'ir.actions.client,%d' % acao.id})
        cls.eventos = cls.env.ref('liber_fairs.menu_fairs_root')
        livro = cls.env['product.product'].create({
            'name': 'Livro da Home', 'type': 'consu', 'is_storable': True,
            'list_price': 40.0})
        hoje = date.today()
        cls.fair = cls.env['event.fair'].create({
            'name': 'Feira da Home',
            'date_start': hoje, 'date_end': hoje + timedelta(days=1),
            'company_id': cls.env.company.id,
            'line_ids': [(0, 0, {'product_id': livro.id, 'qty_planned': 5})],
        })
        cls.fair.action_plan()

    def setUp(self):
        super().setUp()
        self.env.registry.clear_cache()

    def _pessoa(self, login, papel, grupos=('base.group_user',)):
        usuario = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': login, 'login': login,
                'company_id': self.env.company.id,
                'company_ids': [(6, 0, [self.env.company.id])],
                'group_ids': [(6, 0, [self.env.ref(g).id for g in grupos])],
            })
        linha = self.env['event.fair.cashier'].create({
            'fair_id': self.fair.id, 'partner_id': usuario.partner_id.id,
            'role': papel})
        return usuario, linha

    def _raizes(self, usuario):
        Menu = self.env['ir.ui.menu'].with_user(usuario)
        visiveis = Menu.browse(Menu._visible_menu_ids()).sudo()
        return visiveis.filtered(lambda m: not m.parent_id)

    def test_atendente_so_ve_os_apps_da_praca(self):
        usuario, linha = self._pessoa('home_atendente', 'operator')
        self.assertEqual(linha.access_state, 'granted')
        raizes = self._raizes(usuario)
        self.assertIn(self.env.ref('point_of_sale.menu_point_root'), raizes)
        self.assertNotIn(self.eventos, raizes,
                         "A atendente só tem o balcão: nem o Eventos")
        self.assertNotIn(self.app_da_casa, raizes)

    def test_supervisor_so_ve_os_apps_da_praca(self):
        usuario, _linha = self._pessoa('home_supervisor', 'manager')
        raizes = self._raizes(usuario)
        self.assertIn(self.eventos, raizes)
        self.assertNotIn(self.app_da_casa, raizes)
        # E dentro do Eventos os menus do supervisor continuam lá. Perdas e
        # Recebimentos não são mais menu (27/11/2026): moram na ficha do
        # evento, que é o menu Eventos.
        Menu = self.env['ir.ui.menu'].with_user(usuario)
        self.assertIn(self.env.ref('liber_fairs.menu_fairs_fairs').id,
                      Menu._visible_menu_ids())

    def test_gente_da_casa_escalada_mantem_a_home(self):
        # Qualquer outro papel além dos da praça: a home não encolhe.
        usuario, _linha = self._pessoa(
            'home_da_casa', 'operator',
            grupos=('base.group_user', 'base.group_partner_manager'))
        raizes = self._raizes(usuario)
        self.assertIn(self.app_da_casa, raizes)
        # O Eventos ela via só pelo menu Recebimentos, que não tinha grupo.
        # Desde 27/11/2026 Recebimentos é botão da feira e a conferência é do
        # supervisor (decisão de 14/11): a operadora fica com o balcão.
        self.assertIn(self.env.ref('point_of_sale.menu_point_root'), raizes)

    def test_entre_feiras_a_home_continua_enxuta(self):
        # Antes de 15/11/2026 a pessoa voltava da feira como usuário interno
        # comum e caía na home inteira da casa (o dono, no tablet, como
        # gerente.feira depois do Retorno). A marca de equipe fica.
        usuario, linha = self._pessoa('home_ex_equipe', 'manager')
        self.fair.action_draft()
        self.assertEqual(linha.access_state, 'ended')
        self.assertFalse(usuario.has_group('liber_fairs_pos.group_fair_cashier'))
        self.assertTrue(usuario.has_group('liber_fairs_pos.group_fair_crew'))
        raizes = self._raizes(usuario)
        self.assertNotIn(self.app_da_casa, raizes)
        self.assertNotIn(self.eventos, raizes,
                         "Sem feira aberta, nem o Eventos")
        self.assertNotIn(self.env.ref('point_of_sale.menu_point_root'), raizes)
        self.assertIn(self.env.ref('mail.menu_root_discuss'), raizes)

    def test_a_marca_nao_e_dadiva_que_o_retorno_tira(self):
        usuario, linha = self._pessoa('home_marca', 'operator')
        marca = self.env.ref('liber_fairs_pos.group_fair_crew')
        self.assertIn(marca, usuario.group_ids)
        self.assertNotIn(marca, linha.granted_group_ids)

    def test_gente_da_casa_depois_da_feira_mantem_a_home(self):
        # Ganha a marca na escala, mas tem outro papel: nada encolhe.
        usuario, _linha = self._pessoa(
            'home_da_casa_depois', 'operator',
            grupos=('base.group_user', 'base.group_partner_manager'))
        self.fair.action_draft()
        self.assertIn(self.app_da_casa, self._raizes(usuario))

    def test_a_marca_sozinha_nao_abre_nada(self):
        # A marca é porta da frente, não chave: quem só a tem não lê feira
        # nenhuma.
        usuario, _linha = self._pessoa('home_so_marca', 'operator')
        self.fair.action_draft()
        with self.assertRaises(AccessError):
            self.env['event.fair'].with_user(usuario).browse(
                self.fair.id).read(['name'])
