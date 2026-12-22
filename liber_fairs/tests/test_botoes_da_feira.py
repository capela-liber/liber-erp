# -*- coding: utf-8 -*-
"""Recebimentos e Perdas moram na ficha de cada feira (27/11/2026).

Eram itens do menu, com as cargas e as perdas de TODAS as feiras numa lista
só, e o dono achou confuso. Agora são botões da feira: o número é o que
espera alguém, e o clique abre só aquela feira.
"""
from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_fairs')
class TestBotoesDaFeira(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.livro = cls.env['product.product'].create({
            'name': 'Título dos botões', 'type': 'consu', 'is_storable': True})
        cls.env['stock.quant']._update_available_quantity(
            cls.livro, cls.warehouse.lot_stock_id, 40)

    def _feira(self, nome):
        fair = self.env['event.fair'].create({
            'name': nome, 'company_id': self.company.id,
            'date_start': date(2026, 11, 25), 'date_end': date(2026, 11, 26),
            'line_ids': [(0, 0, {'product_id': self.livro.id, 'qty_planned': 5})]})
        fair.action_plan()
        return fair

    def _despachar_e_soltar(self, fair):
        """O depósito despacha e valida: a chegada fica esperando a praça."""
        saida = fair.action_ship()
        saida.action_assign()
        for move in saida.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        saida.button_validate()
        return fair.picking_ids.filtered(
            lambda p: p.fair_operation == 'receipt' and p.state != 'done')

    def test_os_botoes_contam_o_que_espera_e_abrem_so_a_feira(self):
        fair = self._feira('Feira dos botões')
        outra = self._feira('Outra feira')
        chegada = self._despachar_e_soltar(fair)
        self._despachar_e_soltar(outra)
        # Uma perda ainda sem motivo e uma já explicada: o botão conta só a
        # que espera alguém.
        self.env['event.fair.loss'].create([
            {'fair_id': fair.id, 'product_id': self.livro.id,
             'qty': 1, 'reason': 'not_received'},
            {'fair_id': fair.id, 'product_id': self.livro.id,
             'qty': 1, 'reason': 'missing'}])
        fair.invalidate_recordset()

        self.assertEqual(fair.receipt_to_check_count, 1)
        self.assertEqual(fair.loss_to_explain_count, 1)
        self.assertEqual(fair.loss_count, 2)

        recebimentos = fair.action_view_receipts()
        achadas = self.env['stock.picking'].search(recebimentos['domain'])
        self.assertEqual(achadas, chegada,
                         "Só a chegada desta feira, não a da outra")
        self.assertEqual(
            recebimentos['context'].get('search_default_filter_to_check'), 1)

        perdas = fair.action_view_losses()
        self.assertEqual(
            self.env['event.fair.loss'].search(perdas['domain']),
            fair.loss_ids)
        self.assertEqual(
            perdas['context'].get('search_default_filter_to_explain'), 1)

    def test_sem_nada_pendente_o_botao_abre_sem_filtro(self):
        """Caso de borda: nada a conferir nem a explicar.

        Abrir filtrado numa lista vazia faz duvidar que exista algo ali.
        """
        fair = self._feira('Feira em dia')
        chegada = self._despachar_e_soltar(fair)
        chegada.action_fair_check()
        fair.invalidate_recordset()
        self.assertEqual(fair.receipt_to_check_count, 0)
        self.assertEqual(fair.receipt_count, 1)
        self.assertFalse(fair.action_view_receipts()['context'].get(
            'search_default_filter_to_check'))
        self.assertFalse(fair.action_view_losses()['context'].get(
            'search_default_filter_to_explain'))

    def test_venda_do_caixa_nao_entra_em_transferencias(self):
        fair = self._feira('Feira com venda')
        self._despachar_e_soltar(fair)
        tipo = self.warehouse.int_type_id
        venda = self.env['stock.picking'].create({
            'picking_type_id': tipo.id,
            'location_id': tipo.default_location_src_id.id,
            'location_dest_id': tipo.default_location_dest_id.id,
            'fair_id': fair.id, 'fair_operation': 'sale'})
        fair.invalidate_recordset()
        dominio = fair.action_view_pickings()['domain']
        vistas = self.env['stock.picking'].search(dominio)
        self.assertNotIn(venda, vistas)
        self.assertEqual(fair.picking_count, len(vistas))
        self.assertTrue(vistas, "A remessa e a chegada continuam lá")

    def test_os_menus_sairam(self):
        for xmlid in ('liber_fairs.menu_fairs_receipts',
                      'liber_fairs.menu_fairs_losses'):
            self.assertFalse(self.env.ref(xmlid, raise_if_not_found=False),
                             "%s devia ter saído do menu" % xmlid)
