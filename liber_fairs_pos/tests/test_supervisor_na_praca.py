# -*- coding: utf-8 -*-
"""A FEIRA INTEIRA PELA MÃO DO SUPERVISOR, e a ficha da transferência fechada.

A equipe da praça confere a carga, fecha o dia, pede reposição, explica
perda e manda a mercadoria de volta. Tudo isso grava estoque, e tudo isso
passa pelos botões da feira, que gravam como sistema e assinam quem apertou.

O que a equipe NÃO faz é editar a transferência à mão: responsável, política
de envio, quantidades, cancelar a chegada. O direito de escrita em
transferência vem do Ponto de Venda e não se tira; desde 14/11/2026 a praça lê
a carga numa ficha só de leitura, e os botões gravam o estoque em sudo, pela
porteira de event.fair._porteira_da_praca.
"""
from datetime import date, timedelta

from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSupervisorNaPraca(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        armazem = cls.env['stock.warehouse'].search(
            [('company_id', '=', company.id)], limit=1)
        cls.livro = cls.env['product.product'].create({
            'name': 'Livro da Praça', 'type': 'consu', 'is_storable': True,
            'list_price': 40.0, 'standard_price': 12.0})
        cls.env['stock.quant']._update_available_quantity(
            cls.livro, armazem.lot_stock_id, 50)
        hoje = date.today()
        cls.fair = cls.env['event.fair'].create({
            'name': 'Feira do Supervisor',
            'date_start': hoje, 'date_end': hoje + timedelta(days=1),
            'company_id': company.id,
            'line_ids': [(0, 0, {
                'product_id': cls.livro.id, 'qty_planned': 10, 'qty_min': 8})],
        })
        cls.fair.action_plan()
        cls.pessoas = {}
        for login, papel in (('praca_supervisor', 'manager'),
                             ('praca_atendente', 'operator')):
            usuario = cls.env['res.users'].with_context(
                no_reset_password=True).create({
                    'name': login, 'login': login,
                    'company_id': company.id,
                    'company_ids': [(6, 0, [company.id])],
                    'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
                })
            cls.env['event.fair.cashier'].create({
                'fair_id': cls.fair.id, 'partner_id': usuario.partner_id.id,
                'role': papel})
            cls.pessoas[papel] = usuario
        saida = cls.fair.action_ship()
        saida.action_assign()
        for move in saida.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        saida.button_validate()

    def _chegada(self):
        return self.fair.picking_ids.filtered(
            lambda p: p.fair_is_arrival and p.state not in ('done', 'cancel'))

    def test_a_feira_inteira_pela_mao_do_supervisor(self):
        sup = self.pessoas['manager']
        fair = self.fair.with_user(sup)

        # A carga chega e ele confere.
        self._chegada().with_user(sup).action_fair_check()
        self.assertEqual(fair.qty_sent, 10)

        # Fecha o primeiro dia: vendeu 3, pede 2 de reposição.
        dia = fair.day_ids.sorted('date')[:1]
        dia.action_fill()
        # Trazer de novo apaga a contagem anterior: o segundo clique também.
        dia.action_fill()
        dia.line_ids.write({'qty_counted': 7, 'qty_replenish': 2})
        dia.action_close()
        self.assertEqual(dia.state, 'closed')
        self.assertEqual(dia.qty_sold, 3)
        self.assertTrue(dia.sudo().replenish_picking_ids,
                        "A reposição saiu no mesmo clique do fechamento")

        # Explica uma perda lançada à mão (a avaria da chuva): o motivo
        # muda, e perda à mão não move estoque -- não sobrou exemplar.
        perda = self.env['event.fair.loss'].with_user(sup).create({
            'fair_id': fair.id, 'product_id': self.livro.id, 'qty': 1,
            'stage': 'fair'})
        perda.write({'reason': 'damaged'})
        self.assertEqual(perda.reason, 'damaged')

        # A reposição chega, e ele confere antes de mandar de volta: carga
        # na estrada não volta pelo Retorno.
        for chegada in self._chegada().filtered('fair_on_the_road'):
            chegada.with_user(sup).action_fair_check()
        # E manda a mercadoria de volta, e sai limpo: o acesso dele acabou
        # ali, e a tela vai para Mensagens com o aviso.
        # A feira do teste vai até amanhã: fechar hoje passa pela janela que
        # pede o motivo (29/11/2026), e o supervisor tem de conseguir usá-la.
        janela = fair.action_ask_early_closing()
        self.assertEqual(janela['res_model'], 'event.fair.early.closing')
        saida = self.env['event.fair.early.closing'].with_user(sup).create({
            'fair_id': fair.id,
            'reason': 'Os organizadores encerraram o evento um dia antes.',
        }).action_confirm()
        self.assertEqual(saida.get('tag'), 'display_notification')
        self.assertEqual(saida['params']['next']['tag'], 'mail.action_discuss')
        self.assertTrue(fair.sudo().return_pending or
                        fair.sudo().state == 'returned')

    def test_a_praca_le_a_transferencia_numa_ficha_fechada(self):
        # O direito de escrita vem do Ponto de Venda e não se tira; a tranca
        # é a tela. Pelo menu Recebimentos e pelo botão da feira, a ficha é
        # a só de leitura, sem responsável, sem política de envio.
        ficha = self.env.ref('liber_fairs.view_fair_receipt_form')
        acao = self.env.ref('liber_fairs.action_fair_receipt')
        self.assertIn(ficha, acao.view_ids.mapped('view_id'))
        arch = ficha.arch
        self.assertIn('edit="0"', arch)
        for campo in ('user_id', 'move_type', 'action_cancel'):
            self.assertNotIn(campo, arch)
        for usuario in self.pessoas.values():
            botao = self.fair.with_user(usuario).action_view_pickings()
            self.assertIn((ficha.id, 'form'), botao.get('views', []))
        # Quem é do depósito continua com a ficha de sempre.
        self.assertNotIn('views', self.fair.action_view_pickings())

    def test_a_atendente_ainda_confere_sozinha(self):
        chegada = self._chegada()
        chegada.with_user(self.pessoas['operator']).action_fair_check()
        self.assertEqual(chegada.state, 'done')
        self.assertEqual(chegada.fair_checked_by_id, self.pessoas['operator'])

    def _conferir(self, usuario, chegou):
        """Pela tela: o botão da ficha abre o assistente, e se corrige a linha."""
        chegada = self._chegada()
        acao = chegada.with_user(usuario).action_open_fair_check()
        assistente = Form(self.env[acao['res_model']].with_user(usuario)
                          .with_context(**acao['context']))
        with assistente.line_ids.edit(0) as linha:
            self.assertEqual(linha.qty_sent, 10)
            self.assertEqual(linha.qty_counted, 10,
                             "Começa com o que foi enviado")
            linha.qty_counted = chegou
        return chegada, assistente.save()

    def test_o_supervisor_corrige_o_que_chegou(self):
        sup = self.pessoas['manager']
        chegada, assistente = self._conferir(sup, 7)
        assistente.action_confirm()
        self.assertEqual(chegada.state, 'done')
        self.assertEqual(chegada.fair_checked_by_id, sup)
        self.assertEqual(self.fair.qty_sent, 7, "Chegaram sete na mesa")
        perda = self.fair.loss_ids
        self.assertEqual(perda.qty, 3)
        self.assertEqual(perda.reason, 'not_received')

    def test_nao_chega_mais_do_que_saiu(self):
        chegada, assistente = self._conferir(self.pessoas['manager'], 11)
        with self.assertRaises(UserError):
            assistente.action_confirm()
        self.assertNotEqual(chegada.state, 'done')

    def test_a_atendente_tambem_conta(self):
        atendente = self.pessoas['operator']
        chegada, assistente = self._conferir(atendente, 10)
        assistente.action_confirm()
        self.assertEqual(chegada.state, 'done')
        self.assertEqual(chegada.fair_checked_by_id, atendente)
        self.assertFalse(self.fair.loss_ids)

    def test_a_perda_so_oferece_o_que_entrou_na_feira(self):
        outro = self.env['product.product'].create({
            'name': 'Livro que não foi à feira', 'type': 'consu',
            'is_storable': True})
        Perda = self.env['event.fair.loss']
        antes = Perda.new({'fair_id': self.fair.id})
        self.assertFalse(antes.fair_product_ids,
                         "Antes de a carga chegar, nada entrou na feira")
        self._chegada().action_fair_check()
        depois = Perda.new({'fair_id': self.fair.id})
        self.assertEqual(depois.fair_product_ids._origin, self.livro)
        self.assertNotIn(outro, depois.fair_product_ids._origin)

    def test_a_volta_ao_armazem_e_do_deposito(self):
        sup = self.pessoas['manager']
        self._chegada().with_user(sup).action_fair_check()
        self.fair.with_context(fair_early_closing=True).action_return()
        despacho = self.fair.picking_ids.filtered(
            lambda p: p.fair_operation == 'return_dispatch'
            and p.state != 'done')
        if despacho:
            despacho.action_assign()
            for m in despacho.move_ids:
                m.quantity = m.product_uom_qty
                m.picked = True
            despacho.button_validate()
        volta = self.fair.picking_ids.filtered(
            lambda p: p.fair_operation == 'return' and p.state != 'done')
        self.assertTrue(volta)
        # Barrado: o acesso caiu no retorno (e, se ainda tivesse papel por
        # outra feira, a volta ao armazém seria do depósito de todo jeito).
        with self.assertRaises(UserError):
            volta.with_user(sup).action_fair_check()
        volta.action_fair_check()  # a casa confere
        self.assertEqual(volta.state, 'done')

    def test_feira_que_voltou_nao_tem_perda_mexida_pela_praca(self):
        sup = self.pessoas['manager']
        perda = self.env['event.fair.loss'].with_user(sup).create({
            'fair_id': self.fair.id, 'product_id': self.livro.id, 'qty': 1,
            'stage': 'fair'})
        # Ele segue escalado em OUTRA feira aberta: o papel não cai.
        outra = self.env['event.fair'].create({
            'name': 'Outra feira dele', 'company_id': self.fair.company_id.id,
            'date_start': self.fair.date_start, 'date_end': self.fair.date_end,
            'line_ids': [(0, 0, {'product_id': self.livro.id, 'qty_planned': 1})],
        })
        outra.action_plan()
        self.env['event.fair.cashier'].create({
            'fair_id': outra.id, 'partner_id': sup.partner_id.id,
            'role': 'manager'})
        self.fair.state = 'returned'
        self.assertTrue(sup.has_group('liber_fairs_pos.group_fair_field'))
        with self.assertRaisesRegex(UserError, 'has come home'):
            perda.with_user(sup).write({'reason': 'damaged'})
        with self.assertRaisesRegex(UserError, 'has come home'):
            self.env['event.fair.loss'].with_user(sup).create({
                'fair_id': self.fair.id, 'product_id': self.livro.id,
                'qty': 1, 'stage': 'fair'})
        self.env['event.fair.loss'].browse(perda.id).write(
            {'reason': 'damaged'})  # a casa explica

    def test_nao_se_retorna_com_carga_na_estrada(self):
        sup = self.pessoas['manager']
        with self.assertRaisesRegex(UserError, 'still has a load on the road'):
            self.fair.with_user(sup).with_context(
                fair_early_closing=True).action_return()
        self.assertEqual(self.fair.state, 'shipped')
