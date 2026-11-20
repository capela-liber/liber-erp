# -*- coding: utf-8 -*-
"""A montagem do cupom. Sem ORM: entra dicionário, sai dicionário.

Roda no runner do Odoo para entrar na mesma suíte do módulo, como o
`test_nfe_payload` do liber_nfe_focus.
"""
from decimal import Decimal

from odoo.tests import TransactionCase, tagged

from ..models import nfce_payload


def item(bruto, desconto=None, **kw):
    dados = {
        'codigo': '9780000000002', 'descricao': 'Livro de teste',
        'ncm': '49019900', 'cfop': '5102', 'unidade': 'UN',
        'quantidade': 1, 'valor_unitario': bruto, 'valor_bruto': bruto,
        'icms_origem': 0, 'codigo_beneficio_fiscal': 'SP070130',
        'ibs_cbs_situacao_tributaria': '410',
        'ibs_cbs_classificacao_tributaria': '410008',
    }
    if desconto:
        dados['valor_desconto'] = desconto
    dados.update(kw)
    return dados


EMITENTE = {'cnpj': '03.004.307/0001-59', 'regime_tributario': 3}
NOTA = {'data_emissao': '2026-11-19T15:00:00-03:00'}


@tagged('post_install', '-at_install', 'liber_pos_nfce')
class TestNfcePayload(TransactionCase):

    # --- caminho feliz ------------------------------------------------
    def test_balcao_sem_comprador(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(50.0), item(30.0)],
            [{'forma': '01', 'valor': 80.0}])
        self.assertEqual(payload['cnpj_emitente'], '03004307000159')
        self.assertEqual(payload['presenca_comprador'], 1)
        self.assertEqual(payload['local_destino'], 1)
        self.assertEqual(payload['modalidade_frete'], 9)
        self.assertEqual(payload['natureza_operacao'], 'Venda ao consumidor')
        self.assertNotIn('cpf_destinatario', payload)
        self.assertNotIn('nome_destinatario', payload)
        # Só o CNPJ do emitente: o endereço a Focus tira do cadastro dela.
        self.assertNotIn('logradouro_emitente', payload)
        self.assertEqual(len(payload['items']), 2)
        primeiro = payload['items'][0]
        self.assertEqual(primeiro['numero_item'], 1)
        self.assertEqual(primeiro['cfop'], '5102')
        self.assertEqual(primeiro['icms_situacao_tributaria'], '41')
        self.assertEqual(primeiro['codigo_beneficio_fiscal'], 'SP070130')
        self.assertEqual(primeiro['ibs_cbs_classificacao_tributaria'], '410008')
        self.assertEqual(payload['formas_pagamento'], [
            {'forma_pagamento': '01', 'valor_pagamento': '80.00'}])
        self.assertEqual(nfce_payload.missing_fields(payload), [])

    def test_simples_nacional_sai_com_csosn(self):
        payload = nfce_payload.build_payload(
            NOTA, dict(EMITENTE, regime_tributario=1), [item(10.0)],
            [{'forma': '17', 'valor': 10.0}])
        self.assertEqual(payload['items'][0]['icms_situacao_tributaria'], '400')

    def test_comprador_com_cpf(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0)], [{'forma': '01', 'valor': 10.0}],
            destinatario={'nome': 'Maria Leitora', 'cpf': '123.456.789-09'})
        self.assertEqual(payload['cpf_destinatario'], '12345678909')
        self.assertEqual(payload['nome_destinatario'], 'Maria Leitora')
        self.assertEqual(payload['indicador_inscricao_estadual_destinatario'], 9)

    def test_homologacao_troca_o_nome_do_comprador(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0)], [{'forma': '01', 'valor': 10.0}],
            destinatario={'nome': 'Maria Leitora', 'cpf': '12345678909'},
            homologacao=True)
        self.assertEqual(payload['nome_destinatario'],
                         'NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL')

    def test_cartao_sai_nao_integrado(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0)], [{'forma': '03', 'valor': 10.0}])
        self.assertEqual(payload['formas_pagamento'][0]['tipo_integracao'], '2')

    # --- desconto global ----------------------------------------------
    def test_desconto_global_rateado_bate_o_total(self):
        """10% de desconto em três itens que não dividem redondo."""
        itens = [item(33.33), item(33.33), item(33.34)]
        rateado = nfce_payload.ratear_desconto(itens, 10.0)
        soma = sum(Decimal(i['valor_desconto']) for i in rateado)
        self.assertEqual(soma, Decimal('10.00'))
        # Os de entrada não foram tocados.
        self.assertNotIn('valor_desconto', itens[0])

    def test_desconto_global_soma_ao_desconto_do_item(self):
        rateado = nfce_payload.ratear_desconto([item(100.0, desconto=20.0)], 8.0)
        self.assertEqual(rateado[0]['valor_desconto'], '28.00')

    def test_desconto_global_entra_na_nota(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(60.0), item(40.0)],
            [{'forma': '01', 'valor': 90.0}], desconto_global=10.0)
        self.assertEqual(nfce_payload.total_da_nota(payload), Decimal('90.00'))
        self.assertEqual(nfce_payload.missing_fields(payload), [])

    def test_desconto_maior_que_a_venda_e_erro(self):
        with self.assertRaises(ValueError):
            nfce_payload.ratear_desconto([item(10.0)], 10.01)

    def test_desconto_zero_nao_mexe(self):
        itens = [item(10.0)]
        self.assertEqual(nfce_payload.ratear_desconto(itens, 0), itens)

    # --- pagamento ----------------------------------------------------
    def test_pagamentos_agrupam_por_forma(self):
        formas = nfce_payload.formas_de_pagamento(
            [{'forma': '01', 'valor': 5.0}, {'forma': '17', 'valor': 10.0},
             {'forma': '01', 'valor': 5.0}], 20.0)
        self.assertEqual(formas, [
            {'forma_pagamento': '01', 'valor_pagamento': '10.00'},
            {'forma_pagamento': '17', 'valor_pagamento': '10.00'}])

    def test_pagamento_maior_que_a_nota_e_abatido(self):
        """O centavo do arredondamento não pode virar 'troco não declarado'."""
        formas = nfce_payload.formas_de_pagamento(
            [{'forma': '03', 'valor': 10.01}], 10.0)
        self.assertEqual(formas[0]['valor_pagamento'], '10.00')

    def test_pagamento_zero_ou_negativo_cai_fora(self):
        formas = nfce_payload.formas_de_pagamento(
            [{'forma': '01', 'valor': 0}, {'forma': '01', 'valor': -5},
             {'forma': '04', 'valor': 10.0}], 10.0)
        self.assertEqual([f['forma_pagamento'] for f in formas], ['04'])

    # --- o que barra antes da viagem -----------------------------------
    def test_pagamento_menor_que_a_nota_e_apontado(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0)], [{'forma': '01', 'valor': 9.0}])
        faltando = nfce_payload.missing_fields(payload)
        self.assertTrue(any('formas_pagamento' in f for f in faltando), faltando)

    def test_item_sem_ncm_e_apontado(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0, ncm=None)],
            [{'forma': '01', 'valor': 10.0}])
        self.assertIn('items[1].codigo_ncm', nfce_payload.missing_fields(payload))

    def test_cpf_torto_nao_vai(self):
        payload = nfce_payload.build_payload(
            NOTA, EMITENTE, [item(10.0)], [{'forma': '01', 'valor': 10.0}],
            destinatario={'nome': 'Fulano', 'cpf': '123'})
        self.assertNotIn('cpf_destinatario', payload)
        self.assertNotIn('nome_destinatario', payload)
