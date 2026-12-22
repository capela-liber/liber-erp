# -*- coding: utf-8 -*-
"""Conferir a carga: quanto chegou de cada título (14/11/2026).

Pedido do dono, testando como gerente da feira: "consegui confirmar, super
direto, mas não deu pra corrigir a quantidade". A ficha da chegada é só de
leitura (o direito de escrita em transferência vem do Ponto de Venda e não se
tira), então a quantidade se diz aqui: uma linha por título, já preenchida com
o que foi enviado. Corrige-se só o que faltou.

A falta não precisa de explicação na hora: vira perda "Não recebido (a
explicar)", pelo mesmo caminho de sempre (`stock.picking._action_done`).
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EventFairReceiptCheck(models.TransientModel):
    _name = 'event.fair.receipt.check'
    _description = 'Count a Fair Load'

    picking_id = fields.Many2one(
        'stock.picking', string='Load', required=True, readonly=True)
    line_ids = fields.One2many(
        'event.fair.receipt.check.line', 'check_id', string='Titles')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        picking = self.env['stock.picking'].browse(res.get('picking_id'))
        if picking and 'line_ids' in fields_list:
            res['line_ids'] = [(0, 0, {
                'move_id': move.id,
                'qty_sent': move.product_uom_qty,
                'qty_counted': move.product_uom_qty,
            }) for move in picking.move_ids.filtered(
                # Linha cancelada é título que não saiu: não há o que contar.
                lambda m: m.state not in ('done', 'cancel'))]
        return res

    def action_confirm(self):
        self.ensure_one()
        mais = self.line_ids.filtered(lambda l: l.qty_counted > l.qty_sent)
        if mais:
            # Mais do que saiu não chega: é contagem errada, ou livro de outra
            # caixa. Aceitar inventaria estoque que não existe.
            raise UserError(_(
                "More arrived than was sent: %s. Count again: copies that "
                "were not sent cannot arrive.",
                ', '.join(mais.mapped('product_id.display_name'))))
        if self.line_ids.filtered(lambda l: l.qty_counted < 0):
            raise UserError(_("An arrived quantity cannot be negative."))
        self.picking_id.action_fair_check(
            {l.move_id.id: l.qty_counted for l in self.line_ids})
        return {'type': 'ir.actions.act_window_close'}


class EventFairReceiptCheckLine(models.TransientModel):
    _name = 'event.fair.receipt.check.line'
    _description = 'Count a Fair Load: Title'

    check_id = fields.Many2one(
        'event.fair.receipt.check', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True)
    product_id = fields.Many2one(
        related='move_id.product_id', string='Title')
    qty_sent = fields.Float(
        string='Sent', digits='Product Unit', readonly=True)
    qty_counted = fields.Float(
        string='Arrived', digits='Product Unit',
        help="What actually came in the box. Starts as what was sent: "
             "correct only what is missing.")
