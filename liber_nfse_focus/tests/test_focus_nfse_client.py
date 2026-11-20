# -*- coding: utf-8 -*-
"""O HTTP da NFS-e com uma sessão falsa: nada sai para a rede."""
import json

from odoo.tests import BaseCase, tagged

from odoo.addons.liber_nfe_focus.models.focus_client import (
    BASE_URLS, FocusError, FocusValidationError,
)

from ..models.focus_nfse_client import FocusNfseClient


class FakeResponse(object):
    def __init__(self, status_code, payload=None, content=b''):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload) if payload is not None else ''
        self.content = content

    def json(self):
        if self._payload is None:
            raise ValueError('sem JSON')
        return self._payload


class FakeSession(object):
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def request(self, method, url, **kwargs):
        self.chamadas.append(dict(kwargs, method=method, url=url))
        return self.respostas.pop(0) if self.respostas else FakeResponse(200, {})


@tagged('post_install', '-at_install', 'focus_nfse')
class TestFocusNfseClient(BaseCase):

    def _client(self, *respostas):
        sessao = FakeSession(*respostas)
        return FocusNfseClient('tok', ambiente='homologacao', session=sessao), sessao

    def test_emitir_vai_para_nfse_com_ref(self):
        client, sessao = self._client(
            FakeResponse(201, {'status': 'processando_autorizacao'}))
        resposta = client.emitir_nfse('LOGO-7-NFSE-1', {'servico': {}})
        chamada = sessao.chamadas[0]
        self.assertEqual(chamada['method'], 'POST')
        self.assertEqual(chamada['url'], BASE_URLS['homologacao'] + '/v2/nfse')
        self.assertEqual(chamada['params'], {'ref': 'LOGO-7-NFSE-1'})
        self.assertEqual(chamada['auth'], ('tok', ''))
        self.assertEqual(resposta['status'], 'processando_autorizacao')

    def test_consultar_e_cancelar(self):
        client, sessao = self._client(FakeResponse(200, {'status': 'autorizado'}),
                                      FakeResponse(200, {'status': 'cancelado'}))
        client.consultar_nfse('R1')
        client.cancelar_nfse('R1', 'Serviço faturado em duplicidade')
        self.assertEqual(sessao.chamadas[0]['url'],
                         BASE_URLS['homologacao'] + '/v2/nfse/R1')
        cancel = sessao.chamadas[1]
        self.assertEqual(cancel['method'], 'DELETE')
        self.assertEqual(json.loads(cancel['data'].decode()),
                         {'justificativa': 'Serviço faturado em duplicidade'})

    def test_justificativa_curta_nem_sai(self):
        client, sessao = self._client()
        with self.assertRaises(FocusError):
            client.cancelar_nfse('R1', 'curta')
        self.assertEqual(sessao.chamadas, [])

    def test_recusa_da_focus_vira_excecao_legivel(self):
        client, _s = self._client(FakeResponse(422, {
            'codigo': 'erro_validacao', 'mensagem': 'item_lista_servico inválido'}))
        with self.assertRaises(FocusValidationError) as ctx:
            client.emitir_nfse('R1', {})
        self.assertIn('item_lista_servico', ctx.exception.message)

    def test_pdf_fora_da_focus_baixa_sem_token(self):
        client, sessao = self._client(FakeResponse(200, content=b'%PDF'))
        conteudo = client.baixar_documento('https://bucket.s3.amazonaws.com/n.pdf')
        self.assertEqual(conteudo, b'%PDF')
        self.assertNotIn('auth', sessao.chamadas[0])

    def test_xml_relativo_baixa_com_token(self):
        client, sessao = self._client(FakeResponse(200, content=b'<NFe/>'))
        client.baixar_documento('/arquivos/n.xml')
        self.assertEqual(sessao.chamadas[0]['auth'], ('tok', ''))
        self.assertEqual(sessao.chamadas[0]['url'],
                         BASE_URLS['homologacao'] + '/arquivos/n.xml')
