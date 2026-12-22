# -*- coding: utf-8 -*-
"""Gente da casa escalada numa feira: não perde nada, e não ganha a casa.

27/11/2026, com as Feiras da USP na rua. A gerente comercial se pôs na equipe
de um lançamento, recebeu o papel de atendente, e as regras da praça passaram
a ser as únicas dela em transferência, evento e caixa: via 2 transferências de
12.442 e não abria um acerto. O contrário também não serve: o editor que vai
vender no lançamento do livro dele não pode virar gerente de feiras.

A regra, por modelo: a pessoa teria este direito SEM os papéis da praça?
Teria -- a regra da praça não a alcança. Não teria -- vale.
"""
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged
from .common import configurar_caixas_de_feira

GERENTE = 'tour_casa_gerente'
EDITOR = 'tour_casa_editor'
SO_PRACA = 'tour_so_praca'


class PalcoDaCasa:
    """Duas feiras com caixa, uma transferência da casa, e três pessoas."""

    def _montar(self):
        self.company = configurar_caixas_de_feira(self.env, self.env.company)
        self.armazem = self.env['stock.warehouse'].search(
            [('company_id', '=', self.company.id)], limit=1)
        self.livro = self.env['product.product'].create({
            'name': 'Título da Casa', 'type': 'consu', 'is_storable': True})
        self.env['stock.quant']._update_available_quantity(
            self.livro, self.armazem.lot_stock_id, 60)
        # Um aplicativo aberto a todo usuário interno: a home da praça o
        # esconde, a de quem é da casa não.
        acao = self.env['ir.actions.client'].create(
            {'name': 'App da casa', 'tag': 'reload'})
        self.env['ir.ui.menu'].create(
            {'name': 'App da casa', 'action': 'ir.actions.client,%d' % acao.id})

        estoque = self.env.ref('stock.group_stock_user')
        self.gerente = self._usuario(GERENTE, 'Gerente da Casa', (
            self.env.ref('liber_fairs.group_fair_manager') | estoque))
        # Tem papel na casa e mexe com transferência (as tiragens que
        # chegam), mas não é de Feiras nem de PDV.
        self.editor = self._usuario(EDITOR, 'Editor da Casa', estoque)
        self.so_praca = self._usuario(
            SO_PRACA, 'Atendente Contratada', self.env['res.groups'])

        self.minha = self._feira('Lançamento da Casa')
        self.alheia = self._feira('Feira de Outra Equipe')
        colega = self.env['res.partner'].create({'name': 'Colega de Fora'})
        self.env['event.fair.cashier'].create(
            {'fair_id': self.alheia.id, 'partner_id': colega.id})
        # A transferência que não é de feira nenhuma: a do acerto.
        self.da_casa = self.env['stock.picking'].create({
            'picking_type_id': self.armazem.int_type_id.id,
            'location_id': self.armazem.lot_stock_id.id,
            'location_dest_id': self.armazem.lot_stock_id.id,
            'origin': 'Acerto da casa',
        })
        (self.minha | self.alheia).action_plan()

    def _usuario(self, login, nome, grupos):
        grupos |= self.env.ref('base.group_user')
        return self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': nome, 'login': login, 'password': login,
                'lang': 'pt_BR',
                'company_id': self.company.id,
                'company_ids': [(6, 0, [self.company.id])],
                'group_ids': [(6, 0, grupos.ids)]})

    def _feira(self, nome):
        return self.env['event.fair'].create({
            'name': nome, 'date_start': date.today(),
            'date_end': date.today(), 'company_id': self.company.id,
            'line_ids': [(0, 0, {
                'product_id': self.livro.id, 'qty_planned': 6})]})

    def _escalar(self, usuario, role='operator'):
        linha = self.env['event.fair.cashier'].create({
            'fair_id': self.minha.id, 'partner_id': usuario.partner_id.id,
            'role': role})
        for feira in self.minha | self.alheia:
            feira.action_open_pos()
        self.env.invalidate_all()
        return linha

    def _ve(self, usuario, modelo, dominio=()):
        return self.env[modelo].with_user(usuario).search(list(dominio))


@tagged('post_install', '-at_install', 'liber_fairs_pos')
class TestGenteDaCasaNaEquipe(PalcoDaCasa, TransactionCase):

    def setUp(self):
        super().setUp()
        self._montar()

    def test_quem_ja_era_de_feiras_continua_vendo_tudo(self):
        """Caminho feliz: a gerente se escala e não perde nada."""
        antes = len(self._ve(self.gerente, 'stock.picking'))
        linha = self._escalar(self.gerente)
        self.assertIn(self.env.ref('liber_fairs_pos.group_fair_cashier'),
                      self.gerente.all_group_ids, "Ela recebeu o papel")
        self.assertEqual(len(self._ve(self.gerente, 'stock.picking')), antes,
                         "Entrar na equipe não pode esconder transferência")
        self.assertIn(self.da_casa, self._ve(self.gerente, 'stock.picking'))
        self.assertEqual(
            self._ve(self.gerente, 'event.fair') & (self.minha | self.alheia),
            self.minha | self.alheia, "Os eventos da casa continuam dela")
        caixas = self.minha.pos_config_ids | self.alheia.pos_config_ids
        self.assertEqual(self._ve(self.gerente, 'pos.config') & caixas, caixas)
        self.assertTrue(linha.pos_config_id)
        # E gravar, que é o que o acerto faz.
        self.da_casa.with_user(self.gerente).write({'note': 'conferido'})

    def test_quem_e_da_casa_e_nao_de_feiras_ve_so_o_evento_dele(self):
        """Edge: o editor não perde o que tinha e não vira gerente de feiras."""
        antes = len(self._ve(self.editor, 'stock.picking'))
        linha = self._escalar(self.editor)
        self.assertEqual(len(self._ve(self.editor, 'stock.picking')), antes,
                         "As transferências que ele já via continuam ali")
        self.assertIn(self.da_casa, self._ve(self.editor, 'stock.picking'))
        self.assertEqual(self._ve(self.editor, 'event.fair'), self.minha,
                         "De feiras ele vê a dele, e só")
        self.assertEqual(self._ve(self.editor, 'pos.config'),
                         linha.pos_config_id, "E o caixa dele, e só")
        self.assertFalse(self.editor.fair_crew_only(),
                         "Ele é da casa: a home dele não encolhe")

    def test_evento_alheio_da_erro_de_acesso_para_o_editor(self):
        """Erro: abrir a feira dos outros continua barrado."""
        self._escalar(self.editor)
        with self.assertRaises(AccessError):
            self.alheia.with_user(self.editor).read(['name'])
        with self.assertRaises(AccessError):
            self.alheia.pos_config_ids.with_user(self.editor).read(['name'])

    def test_quem_e_so_da_praca_continua_preso_ao_evento(self):
        """O conserto não solta quem a regra foi feita para prender."""
        self._escalar(self.so_praca)
        self.assertTrue(self.so_praca.fair_crew_only())
        self.assertNotIn(self.da_casa, self._ve(self.so_praca, 'stock.picking'))
        self.assertEqual(self._ve(self.so_praca, 'event.fair'), self.minha)
        self.assertFalse(
            self._ve(self.so_praca, 'pos.config') & self.alheia.pos_config_ids)

    def test_o_pdv_que_veio_com_o_papel_de_atendente_nao_conta(self):
        """A pergunta é pelo direito PRÓPRIO, não pelo que a feira deu."""
        self._escalar(self.editor)
        self.assertTrue(self.editor.has_group('point_of_sale.group_pos_user'))
        self.assertFalse(
            self.editor.fair_has_outside_group('point_of_sale.group_pos_user'))
        self.assertTrue(
            self.editor.fair_has_outside_group('stock.group_stock_user'))
        self.assertTrue(
            self.gerente.fair_has_outside_group('liber_fairs.group_fair_user'))
        self.assertFalse(
            self.gerente.fair_has_outside_group('grupo.que_nao_existe'))

    def test_as_regras_do_banco_ja_fazem_a_pergunta(self):
        """A migração entrou: nenhuma regra da praça com o domínio antigo."""
        regras = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'liber_fairs_pos'), ('model', '=', 'ir.rule'),
            ('name', '=like', 'rule_fair_%')])
        self.assertTrue(regras)
        for dado in regras:
            self.assertIn('user.fair_', self.env['ir.rule'].sudo().browse(
                dado.res_id).domain_force, dado.name)
            self.assertTrue(dado.noupdate, "A trava volta depois da migração")


@tagged('post_install', '-at_install', 'liber_fairs_pos_tour')
class TestTourGenteDaCasa(PalcoDaCasa, HttpCase):

    def test_a_gerente_escalada_continua_com_a_casa_na_tela(self):
        self._montar()
        self._escalar(self.gerente)
        self.start_tour('/odoo', 'fair_house_manager_tour', login=GERENTE)
        self.start_tour('/odoo/action-stock.action_picking_tree_all/%d'
                        % self.da_casa.id,
                        'fair_house_pickings_tour', login=GERENTE)

    def test_o_editor_escalado_ve_o_caixa_dele_e_as_transferencias(self):
        self._montar()
        self._escalar(self.editor)
        self.start_tour('/odoo', 'fair_house_editor_tour', login=EDITOR)
        self.start_tour('/odoo/action-stock.action_picking_tree_all/%d'
                        % self.da_casa.id,
                        'fair_house_pickings_tour', login=EDITOR)
