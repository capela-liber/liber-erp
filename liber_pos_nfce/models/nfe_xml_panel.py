# -*- coding: utf-8 -*-
from odoo import fields, models


class NfeXmlPanel(models.Model):
    """A NFC-e no painel de notas sabe de que venda de caixa veio."""
    _inherit = 'nfe.xml.panel'

    pos_order_id = fields.Many2one(
        'pos.order', string='Pedido do PDV', index='btree_not_null',
        ondelete='set null', copy=False, readonly=True,
        help="A venda de caixa que gerou esta NFC-e.")

    def action_import_xml_file(self):
        """O canal da NFC-e é o do CAIXA, não o do cliente.

        A leitura do XML troca o canal pelo do contato da nota. No cupom
        quase nunca há contato, e quando há (CPF na nota) é um consumidor sem
        canal: a venda de feira sairia do canal da feira no instante em que o
        cron lesse o XML. Depois da leitura, o canal do caixa volta.
        """
        res = super().action_import_xml_file()
        for nota in self.filtered('pos_order_id'):
            canal = nota.pos_order_id._nfce_canal_de_vendas()
            if canal and nota.team_id != canal:
                nota.team_id = canal
        return res
