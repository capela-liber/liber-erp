# -*- coding: utf-8 -*-
"""O endereço do comprador vem do detalhe do Olist (17/12/2026).

A importação nunca precisou dele -- a etiqueta é do Olist -- e 1.386 de 1.765
vendas do Olist ficaram sem CEP no Odoo. Quando o livro sai por outro caminho
(o dropship da Meta), sem CEP não há cotação nem entrega.
"""
import copy
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.liber_olist.models import olist_client

from .test_orders import DETALHE_ML, LISTAGEM

CLIENTE = {'endereco': "Rua do Comprador", 'numero': '10', 'complemento': '',
           'bairro': "Pinheiros", 'cep': '05422-000', 'cidade': "São Paulo",
           'uf': 'SP', 'fone': '11 3000-0000'}
ENTREGA = {'nome_destinatario': "Jorge no trabalho", 'endereco': "Av. Paulista",
           'numero': '900', 'complemento': "conj. 51", 'bairro': "Bela Vista",
           'cep': '01310-100', 'cidade': "São Paulo", 'uf': 'SP', 'fone': ''}


def detalhe(cliente=None, entrega=None, doc='171.037.078-55'):
    dados = copy.deepcopy(DETALHE_ML)
    dados['cliente'].update(cliente or {})
    dados['cliente']['cpf_cnpj'] = doc
    if entrega is not None:
        dados['endereco_entrega'] = entrega
    return dados


@tagged('post_install', '-at_install')
class TestOlistEndereco(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['olist.account'].search([]).write({'active': False})
        cls.account = cls.env['olist.account'].create({
            'name': "Olist Endereço", 'company_id': cls.env.company.id,
            'token': "TOKEN-E", 'read_only': True,
        })
        cls.livro = cls.env['product.product'].create({
            'name': "A toca iluminada", 'barcode': "9788577158355",
            'list_price': 49.0, 'type': 'consu', 'is_storable': True,
        })
        cls.env['ir.config_parameter'].sudo().set_param(
            'liber_olist.despacho_politica', 'sem_nota')

    def _importa(self, dados):
        with patch.object(olist_client, 'list_pedidos',
                          return_value=iter(LISTAGEM)):
            self.account._pull_orders(interactive=False)
        pedido = self.env['olist.order'].search(
            [('account_id', '=', self.account.id), ('numero', '=', '1')])
        with patch.object(olist_client, 'get_pedido', return_value=dados):
            pedido._read_detail()
        pedido._import_to_odoo()
        return pedido

    def test_comprador_sem_endereco_recebe_o_do_olist(self):
        pedido = self._importa(detalhe(CLIENTE, entrega={}))
        cliente = pedido.sale_order_id.partner_id
        self.assertEqual(cliente.zip, '05422-000')
        self.assertEqual(cliente.street, "Rua do Comprador, 10")
        self.assertEqual(cliente.street2, "Pinheiros")
        self.assertEqual(cliente.state_id.code, 'SP')
        # entrega no mesmo endereço: a venda entrega na própria ficha
        self.assertEqual(pedido.sale_order_id.partner_shipping_id, cliente)

    def test_entrega_em_outro_endereco_vira_contato_de_entrega(self):
        pedido = self._importa(detalhe(CLIENTE, ENTREGA))
        venda = pedido.sale_order_id
        entrega = venda.partner_shipping_id
        self.assertEqual(entrega.parent_id, venda.partner_id)
        self.assertEqual(entrega.type, 'delivery')
        self.assertEqual(entrega.zip, '01310-100')
        self.assertEqual(entrega.name, "Jorge no trabalho")
        # o complemento vai antes do número, que fica no fim da linha
        self.assertEqual(entrega.street, "Av. Paulista (conj. 51), 900")
        # reler e reimportar não duplica o contato
        self.assertEqual(pedido._contato_de_entrega(venda.partner_id), entrega)

    def test_endereco_do_cadastro_nao_se_apaga(self):
        existente = self.env['res.partner'].create({
            'name': "Jorge Sallum", 'vat': '171.037.078-55',
            'street': "Rua Antiga, 1", 'zip': '04000-000', 'city': "São Paulo"})
        pedido = self._importa(detalhe(CLIENTE, entrega={}))
        self.assertEqual(pedido.sale_order_id.partner_id, existente)
        self.assertEqual(existente.street, "Rua Antiga, 1")
        self.assertEqual(existente.zip, '04000-000')
        # a entrega do Olist é outra: contato de entrega, a ficha intacta
        self.assertEqual(pedido.sale_order_id.partner_shipping_id.zip,
                         '05422-000')

    def test_contato_generico_do_canal_nunca_recebe_endereco(self):
        pedido = self._importa(detalhe(CLIENTE, ENTREGA, doc=''))
        generico = pedido.sale_order_id.partner_id
        self.assertFalse(generico.vat)
        self.assertFalse(generico.zip)
        self.assertEqual(pedido.sale_order_id.partner_shipping_id.parent_id,
                         generico)

    def test_detalhe_sem_cep_nao_inventa_nada(self):
        pedido = self._importa(detalhe({'cep': ''}, entrega={}))
        venda = pedido.sale_order_id
        self.assertFalse(venda.partner_id.zip)
        self.assertEqual(venda.partner_shipping_id, venda.partner_id)
