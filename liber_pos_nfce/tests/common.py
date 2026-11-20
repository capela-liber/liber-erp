# -*- coding: utf-8 -*-
"""Um balcão com NFC-e, pronto para vender, e uma Focus de mentira.

O ORM é de verdade: caixa, sessão, pedido, pagamento. O que se troca é só a
rede -- `_nfce_client` devolve um cliente falso que grava o que recebeu e
responde o que o teste mandar.
"""
from unittest.mock import patch

from odoo.tests import TransactionCase

from odoo.addons.liber_nfe_focus.models.focus_client import FocusError

AUTORIZADA = {
    'status': 'autorizado', 'status_sefaz': '100',
    'mensagem_sefaz': 'Autorizado o uso da NF-e',
    'chave_nfe': 'NFe35261103004307000159650010000000011000000019',
    'numero': '1', 'serie': '1',
    'caminho_xml_nota_fiscal': '/arquivos/nfce.xml',
    'caminho_danfe': '/notas_fiscais_consumidor/NFe3526.html',
    'qrcode_url': 'https://www.homologacao.nfce.fazenda.sp.gov.br/qrcode?p=x',
    'url_consulta_nf': 'https://www.homologacao.nfce.fazenda.sp.gov.br/consulta',
}
REJEITADA = {
    'status': 'erro_autorizacao', 'status_sefaz': '464',
    'mensagem_sefaz': 'Rejeição: Código de Hash no QR-Code difere do calculado',
}


class FocusFalsa(object):
    def __init__(self, respostas=None, erro=None):
        self.respostas = list(respostas or [AUTORIZADA])
        self.erro = erro
        self.emissoes = []
        self.cancelamentos = []
        self.base_url = 'https://homologacao.focusnfe.com.br'

    def emitir_nfce(self, ref, payload):
        self.emissoes.append((ref, payload))
        if self.erro:
            raise self.erro
        return self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]

    def consultar_nfce(self, ref, completa=True):
        return self.respostas[0]

    def cancelar_nfce(self, ref, justificativa):
        self.cancelamentos.append((ref, justificativa))
        return dict(AUTORIZADA, status='cancelado',
                    caminho_xml_cancelamento='/arquivos/canc.xml')

    def baixar(self, caminho):
        return b'<nfeProc/>'


class BalcaoNfceCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'vat': '03004307000159',
            'focus_ambiente': 'homologacao',
            'focus_token_homologacao': 'tok-teste',
            'focus_regime_tributario': '3',
            'focus_ncm_padrao': '49019900',
            'focus_ref_prefix': 'TESTE',
        })
        Journal = cls.env['account.journal']
        caixa = Journal.create({'name': 'Gaveta NFC-e', 'type': 'cash',
                                'code': 'GNFC', 'company_id': cls.company.id})
        banco = Journal.create({'name': 'Maquininha NFC-e', 'type': 'bank',
                                'code': 'MNFC', 'company_id': cls.company.id})
        Metodo = cls.env['pos.payment.method']
        cls.dinheiro = Metodo.create({'name': 'Dinheiro NFC-e',
                                      'journal_id': caixa.id})
        cls.cartao = Metodo.create({'name': 'Cartão NFC-e',
                                    'journal_id': banco.id,
                                    'nfce_forma_pagamento': '04'})
        cls.config = cls.env['pos.config'].create({
            'name': 'Balcão NFC-e',
            'payment_method_ids': [(6, 0, [cls.dinheiro.id, cls.cartao.id])],
            'nfce_enabled': True,
        })
        cls.livro = cls.env['product.product'].create({
            'name': 'Livro do Balcão', 'type': 'consu',
            'list_price': 50.0, 'barcode': '9780000000002',
            'available_in_pos': True, 'taxes_id': [(6, 0, [])],
        })
        cls.marcador = cls.env['product.product'].create({
            'name': 'Marcador', 'type': 'consu', 'list_price': 10.0,
            'available_in_pos': True, 'taxes_id': [(6, 0, [])],
        })
        cls.sessao = cls.env['pos.session'].create({
            'config_id': cls.config.id, 'user_id': cls.env.user.id})
        cls.sessao.action_pos_session_open()

    def _pedido(self, linhas, pagamentos, troco=0.0, to_invoice=False,
                partner=None):
        """Pedido em rascunho, com pagamentos, ainda não processado.

        `linhas` = [(produto, qty, preço unitário, subtotal)]
        `pagamentos` = [(método, valor)]
        """
        total = sum(l[3] for l in linhas)
        pedido = self.env['pos.order'].create({
            'company_id': self.company.id,
            'session_id': self.sessao.id,
            'partner_id': partner.id if partner else False,
            'to_invoice': to_invoice,
            'amount_tax': 0.0,
            'amount_total': total,
            # O núcleo grava o pago como a soma dos pagamentos, troco
            # (negativo) incluído: é o líquido que ficou.
            'amount_paid': total,
            'amount_return': troco,
            'lines': [(0, 0, {
                'product_id': produto.id, 'qty': qty, 'price_unit': preco,
                'price_subtotal': subtotal, 'price_subtotal_incl': subtotal,
                'full_product_name': produto.name,
            }) for produto, qty, preco, subtotal in linhas],
        })
        for metodo, valor in pagamentos:
            self.env['pos.payment'].create({
                'pos_order_id': pedido.id, 'payment_method_id': metodo.id,
                'amount': valor, 'session_id': self.sessao.id})
        if troco:
            self.env['pos.payment'].create({
                'pos_order_id': pedido.id, 'payment_method_id': self.dinheiro.id,
                'amount': -troco, 'is_change': True,
                'session_id': self.sessao.id})
        return pedido

    def _pagar(self, pedido, focus):
        """O caminho do balcão: o núcleo processa o pedido pago."""
        with patch.object(type(pedido), '_nfce_client',
                          lambda self, ambiente=None: focus):
            pedido._process_saved_order(False)
        return pedido

    def _com_focus(self, focus):
        return patch.object(type(self.env['pos.order']), '_nfce_client',
                            lambda self, ambiente=None: focus)


__all__ = ['AUTORIZADA', 'REJEITADA', 'FocusFalsa', 'BalcaoNfceCase',
           'FocusError']
