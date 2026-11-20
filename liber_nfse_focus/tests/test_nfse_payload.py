# -*- coding: utf-8 -*-
"""A regra da NFS-e, sem banco: o JSON, as faltas, o líquido."""
from decimal import Decimal

from odoo.tests import BaseCase, tagged

from ..models import nfse_payload

PRESTADOR = {'cnpj': '24.768.188/0001-80', 'inscricao_municipal': '5473161-5',
             'codigo_municipio': '3550308'}
TOMADOR = {'vat': '16.509.486/0001-28', 'razao_social': 'n-1 Editora',
           'email': 'fiscal@exemplo.com.br', 'telefone': '(11) 3333-4444',
           'endereco': {'logradouro': 'Rua Milton Ribeiro', 'numero': '61',
                        'bairro': 'Vila Guilherme', 'codigo_municipio': '3550308',
                        'uf': 'sp', 'cep': '02055-060'}}
SERVICO = {'valor_servicos': 1000.0, 'iss_retido': False,
           'item_lista_servico': '3158', 'aliquota': 5.0,
           'discriminacao': 'Revisão de originais',
           'ibs_cbs_classificacao_tributaria': '000001',
           'codigo_nbs': '1.1403.10.00', 'codigo_indicador_operacao': '100301'}


@tagged('post_install', '-at_install', 'focus_nfse')
class TestNfsePayload(BaseCase):

    def _payload(self, tomador=None, servico=None, **kw):
        return nfse_payload.build_payload(
            PRESTADOR, tomador or TOMADOR, servico or SERVICO,
            '2026-11-13T10:00:00-03:00', **kw)

    # -- caminho feliz -------------------------------------------------
    def test_payload_completo_para_cnpj(self):
        p = self._payload()
        self.assertEqual(p['prestador'], {'cnpj': '24768188000180',
                                          'inscricao_municipal': '54731615',
                                          'codigo_municipio': '3550308'})
        self.assertEqual(p['tomador']['cnpj'], '16509486000128')
        self.assertNotIn('cpf', p['tomador'])
        self.assertEqual(p['tomador']['telefone'], '1133334444')
        self.assertEqual(p['tomador']['endereco']['uf'], 'SP')
        self.assertEqual(p['tomador']['endereco']['cep'], '02055060')
        self.assertEqual(p['servico']['valor_servicos'], 1000.0)
        self.assertEqual(p['servico']['item_lista_servico'], '3158')
        # São Paulo recusa o município da prestação ([1223]); o do prestador vai.
        self.assertNotIn('codigo_municipio', p['servico'])
        self.assertIs(p['servico']['iss_retido'], False)
        self.assertEqual(p['natureza_operacao'], '1')
        self.assertIs(p['optante_simples_nacional'], False)
        self.assertNotIn('regime_especial_tributacao', p)
        # O ISS é da prefeitura: a nota não o declara.
        self.assertNotIn('valor_iss', p['servico'])

    def test_campos_da_reforma_que_sao_paulo_exige(self):
        """Sem eles a prefeitura devolve [1002], schema da versão 2 (13/11/2026)."""
        p = self._payload()
        self.assertEqual(p['servico']['ibs_cbs_classificacao_tributaria'], '000001')
        self.assertEqual(p['servico']['codigo_nbs'], '114031000')
        self.assertEqual(p['servico']['codigo_indicador_operacao'], '100301')
        self.assertEqual(p['servico']['valor_final_cobrado'], 1000.0)
        self.assertEqual(p['servico']['valor_ipi'], 0)
        for campo in ('exigibilidade_suspensa', 'finalidade_emissao',
                      'indicador_destinatario', 'consumidor_final'):
            self.assertEqual(p[campo], 0, campo)

    def test_retencoes_entram_so_quando_ha(self):
        servico = dict(SERVICO, valor_ir=15.0, valor_csll=10.0, valor_pis=0)
        p = self._payload(servico=servico)
        self.assertEqual(p['servico']['valor_ir'], 15.0)
        self.assertEqual(p['servico']['valor_csll'], 10.0)
        self.assertNotIn('valor_pis', p['servico'])

    def test_liquido_desconta_retencoes_e_iss_retido(self):
        servico = dict(SERVICO, valor_ir=15.0, valor_cofins=30.0,
                       iss_retido=True)
        # 1000 - 15 - 30 - 50 (5% de ISS retido)
        self.assertEqual(nfse_payload.valor_liquido(servico), Decimal('905.00'))

    # -- edge cases ----------------------------------------------------
    def test_fora_de_sao_paulo_o_municipio_do_servico_vai(self):
        prestador = dict(PRESTADOR, codigo_municipio='3534401')  # Osasco
        p = nfse_payload.build_payload(prestador, TOMADOR, SERVICO,
                                       '2026-11-13T10:00:00-03:00')
        self.assertEqual(p['servico']['codigo_municipio'], '3534401')

    def test_pessoa_fisica_vai_como_cpf(self):
        tomador = dict(TOMADOR, vat='102.505.880-13')
        p = self._payload(tomador=tomador)
        self.assertEqual(p['tomador']['cpf'], '10250588013')
        self.assertNotIn('cnpj', p['tomador'])
        self.assertEqual(p['consumidor_final'], 1)

    def test_endereco_sem_rua_nao_vai(self):
        tomador = dict(TOMADOR, endereco={'logradouro': '', 'cep': '01000-000'})
        self.assertNotIn('endereco', self._payload(tomador=tomador)['tomador'])

    def test_arredonda_meio_para_cima(self):
        p = self._payload(servico=dict(SERVICO, valor_servicos=1.005))
        self.assertEqual(p['servico']['valor_servicos'], 1.01)

    def test_simples_e_regime_especial(self):
        p = self._payload(optante_simples_nacional=True,
                          regime_especial_tributacao='6')
        self.assertIs(p['optante_simples_nacional'], True)
        self.assertEqual(p['regime_especial_tributacao'], '6')

    # -- erros ---------------------------------------------------------
    def test_faltas_antes_de_gastar_chamada(self):
        faltas = nfse_payload.missing_fields(
            {'cnpj': '123', 'inscricao_municipal': '', 'codigo_municipio': ''},
            {'vat': '', 'razao_social': ''},
            {'valor_servicos': 0, 'item_lista_servico': '', 'discriminacao': ''})
        texto = ' | '.join(faltas)
        for trecho in ('CNPJ do prestador', 'Inscrição municipal',
                       'Código IBGE', 'CPF ou CNPJ do tomador', 'cClassTrib',
                       'Código NBS', 'cIndOp',
                       'Nome do tomador', 'Código do serviço',
                       'Discriminação', 'Valor do serviço'):
            self.assertIn(trecho, texto)

    def test_completo_nao_falta_nada(self):
        self.assertEqual(
            nfse_payload.missing_fields(PRESTADOR, TOMADOR, SERVICO), [])

    def test_codigo_da_reforma_com_tamanho_errado_falta(self):
        faltas = nfse_payload.missing_fields(
            PRESTADOR, TOMADOR, dict(SERVICO, codigo_nbs='12345'))
        self.assertEqual(len(faltas), 1)
        self.assertIn('Código NBS', faltas[0])

    def test_retencao_maior_que_o_servico_e_recusada(self):
        faltas = nfse_payload.missing_fields(
            PRESTADOR, TOMADOR, dict(SERVICO, valor_ir=600, valor_inss=400))
        self.assertTrue(any('Retenções somam' in f for f in faltas))

    def test_retencao_negativa_e_recusada(self):
        faltas = nfse_payload.missing_fields(
            PRESTADOR, TOMADOR, dict(SERVICO, valor_ir=-1))
        self.assertTrue(any('negativas' in f for f in faltas))

    def test_mensagem_de_erros(self):
        msg = nfse_payload.mensagem_de_erros({'erros': [
            {'codigo': 'L99', 'mensagem': 'Regime inválido',
             'correcao': 'Informe o regime'}, 'solto']})
        self.assertEqual(msg, '[L99] Regime inválido (Informe o regime) | solto')
