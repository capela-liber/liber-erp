# -*- coding: utf-8 -*-
"""Quantos exemplares há NA MESA, no cartão do produto.

Quem vende numa feira precisa saber o que ainda tem em cima da mesa — não o
que existe no armazém, a seiscentos quilômetros. O balcão do PDV não mostra
estoque por padrão, e o que ele mostra no botão de informação é o do armazém.

Aqui a quantidade é a da LOCALIZAÇÃO DA FEIRA, e ela viaja para o balcão junto
com os produtos, num campo só. Sem isso, saber se ainda há um exemplar
significa olhar a pilha — que é exatamente o que ninguém consegue fazer com
fila na frente.
"""
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    fair_qty = fields.Float(
        string='On the table', digits='Product Unit',
        compute='_compute_fair_qty',
        help="Copies of this title on the table of the fair whose register "
             "is open. Zero everywhere else.")

    @api.depends_context('fair_location_id')
    def _compute_fair_qty(self):
        local = self.env.context.get('fair_location_id')
        if not local:
            for produto in self:
                produto.fair_qty = 0.0
            return
        for produto in self.with_context(location=local):
            produto.fair_qty = produto.qty_available

    @api.model
    def _load_pos_data_fields(self, config):
        campos = super()._load_pos_data_fields(config)
        if 'fair_qty' not in campos:
            campos = campos + ['fair_qty']
        return campos


class ProductProduct(models.Model):
    _inherit = 'product.product'

    # O comprimento do pedaço do título é o mesmo das planilhas da Amazon e do
    # Olist (`short_label`, SHORT_TITLE = 34): cabe na coluna e ainda deixa
    # reconhecer o livro.
    FAIR_SHORT_TITLE = 34

    @api.depends_context('fair_short_title')
    def _compute_display_name(self):
        """O RÓTULO CURTO nas vendas da feira (25/11/2026): "ISBN · título…".

        Na planilha de vendas por dia e livro o nome chegava como "[ISBN]
        Título: subtítulo (autor; tradutor; organizador...)", e as linhas
        ficavam ilegíveis. Com a chave `fair_short_title` no contexto -- que
        só a ação das vendas da feira põe --, o livro aparece como nas
        planilhas da Amazon e do Olist: ISBN na frente e o nome cortado com
        reticências. O ISBN não é enfeite: dois títulos da mesma coleção
        começam igual e, cortados no mesmo ponto, virariam o mesmo rótulo.
        Fora dessa tela, nada muda.

        Sem campo novo, de propósito: a feira está na rua e o clone do Mac é
        um só; um reinício do prod com este código não pode quebrar nada.
        """
        super()._compute_display_name()
        if not self.env.context.get('fair_short_title'):
            return
        for produto in self:
            nome = produto.name or ''
            if len(nome) > self.FAIR_SHORT_TITLE:
                nome = nome[:self.FAIR_SHORT_TITLE - 1].rstrip() + '…'
            produto.display_name = '%s · %s' % (
                produto.default_code or '—', nome)
