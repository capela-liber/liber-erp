# -*- coding: utf-8 -*-
"""A grade se soma UMA vez por feira, e continua dizendo a mesma coisa.

Em 27/11/2026, com as duas Feiras da USP vendendo, cada venda do balcão levava
de 4 a 27 segundos para gravar: `_compute_moved` varria todos os movimentos da
feira para cada título da grade (381 títulos x 2.513 movimentos), e a venda o
dispara. O conserto soma por produto numa passada. Estes testes guardam as
duas metades: o número de cada título não se mistura com o do vizinho, e o
custo não volta a crescer com o tamanho da grade.
"""
from datetime import date, timedelta
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'liber_fairs')
class TestGradePassadaUnica(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.produtos = cls.env['product.product'].create([{
            'name': 'Título %s' % letra,
            'type': 'consu',
            'is_storable': True,
            'list_price': 50.0,
        } for letra in 'ABC'])
        for produto in cls.produtos:
            cls.env['stock.quant']._update_available_quantity(
                produto, cls.warehouse.lot_stock_id, 100)
        cls.today = date(2026, 9, 20)

    def _fair(self, quantidades=(10, 20, 30)):
        return self.env['event.fair'].create({
            'name': 'Feira de Três Títulos',
            'date_start': self.today,
            'date_end': self.today + timedelta(days=1),
            'company_id': self.company.id,
            'line_ids': [(0, 0, {'product_id': produto.id, 'qty_planned': qtd})
                         for produto, qtd in zip(self.produtos, quantidades)],
        })

    def _validate(self, pickings):
        pickings.action_assign()
        for move in pickings.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        pickings.button_validate()

    def _pendentes(self, fair, operacao):
        return fair.picking_ids.filtered(
            lambda p: p.fair_operation == operacao
            and p.state not in ('done', 'cancel'))

    def _linha(self, fair, produto):
        return fair.line_ids.filtered(lambda l: l.product_id == produto)

    def _vender_na_mesa(self, fair, produto, qtd):
        """A saída do balcão: da mesa para Clientes, carimbada como venda."""
        clientes = self.env.ref('stock.stock_location_customers')
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': fair.stock_location_id.id,
            'location_dest_id': clientes.id,
            'fair_id': fair.id,
            'fair_operation': 'sale',
            'move_ids': [(0, 0, {
                'product_id': produto.id,
                'product_uom_qty': qtd,
                'product_uom': produto.uom_id.id,
                'location_id': fair.stock_location_id.id,
                'location_dest_id': clientes.id,
            })],
        })
        picking.action_confirm()
        self._validate(picking)
        return picking

    def test_cada_titulo_fica_com_o_seu_numero(self):
        """Caminho feliz: três títulos, e nenhum soma o movimento do outro."""
        fair = self._fair()
        fair.action_plan()
        self._validate(fair.action_ship())
        a, b, c = self.produtos
        self.assertEqual(
            [self._linha(fair, p).qty_in_transit for p in (a, b, c)],
            [10, 20, 30], "Na estrada, cada título com a sua quantidade")
        self.assertEqual(fair.line_ids.mapped('qty_sent'), [0, 0, 0])
        self._validate(self._pendentes(fair, 'receipt'))
        self.assertEqual(
            [self._linha(fair, p).qty_sent for p in (a, b, c)], [10, 20, 30])
        self._vender_na_mesa(fair, b, 4)
        self.assertEqual(
            [self._linha(fair, p).qty_sold for p in (a, b, c)], [0, 4, 0],
            "A venda de um título não pode aparecer no vizinho")
        self.assertEqual(
            [self._linha(fair, p).qty_on_shelf for p in (a, b, c)],
            [10, 16, 30])
        self.assertEqual(
            [self._linha(fair, p).qty_in_transit for p in (a, b, c)],
            [0, 0, 0])

    def test_titulo_sem_movimento_fica_zerado(self):
        """Edge: título posto na grade depois da carga não herda número."""
        fair = self._fair()
        fair.action_plan()
        self._validate(fair.action_ship())
        self._validate(self._pendentes(fair, 'receipt'))
        novo = self.env['product.product'].create({
            'name': 'Título D', 'type': 'consu', 'is_storable': True})
        linha = self.env['event.fair.line'].create({
            'fair_id': fair.id, 'product_id': novo.id, 'qty_planned': 5})
        self.assertEqual(
            (linha.qty_sent, linha.qty_sold, linha.qty_returned,
             linha.qty_lost, linha.qty_in_transit, linha.qty_requested,
             linha.qty_on_shelf),
            (0, 0, 0, 0, 0, 0, 0))

    def test_linha_sem_feira_nao_quebra(self):
        """Erro que não pode acontecer: a linha em branco do formulário.

        Antes de escolher a feira, a linha nova não tem `fair_id`. A soma por
        feira exige UMA feira; sem a guarda, abrir a grade dava `ValueError:
        Expected singleton`.
        """
        linha = self.env['event.fair.line'].new(
            {'product_id': self.produtos[0].id})
        self.assertEqual(linha.qty_on_shelf, 0)
        self.assertEqual(linha.qty_sold, 0)
        with self.assertRaises(ValueError):
            self.env['event.fair']._fair_moved_by_product()

    def test_a_feira_e_somada_uma_vez_e_nao_uma_por_titulo(self):
        """O conserto em si: o custo não cresce com o tamanho da grade."""
        fair = self._fair()
        fair.action_plan()
        self._validate(fair.action_ship())
        self._validate(self._pendentes(fair, 'receipt'))
        Feira = type(self.env['event.fair'])
        original = Feira._fair_moved_by_product
        chamadas = []

        def contando(registro):
            chamadas.append(registro.id)
            return original(registro)

        with patch.object(Feira, '_fair_moved_by_product', contando):
            self._vender_na_mesa(fair, self.produtos[0], 1)
            fair.line_ids.flush_recordset()
            self.assertEqual(self._linha(fair, self.produtos[0]).qty_sold, 1)
        self.assertTrue(chamadas, "A venda tem de recalcular a grade")
        self.assertLessEqual(
            len(chamadas), 4,
            "Três títulos, e a feira foi somada %d vezes: a conta voltou a "
            "ser feita por título" % len(chamadas))
