# -*- coding: utf-8 -*-
"""Os três verbos da NFC-e (modelo 65) na API da Focus, sem ORM.

Herda o transporte do cliente da NF-e 55 -- autenticação, tratamento de
erro, base por ambiente -- e acrescenta só os caminhos `/v2/nfce`. Não se
edita o `liber_nfe_focus`: a NFC-e é outro documento, e o cliente da 55 não
precisa saber que ela existe.

O que a NFC-e tem de diferente, segundo a documentação da Focus (19/11/2026):

  - é SÍNCRONA: a resposta do POST já é o resultado da SEFAZ. Não existe
    `processando_autorizacao` para esperar;
  - a recusa da SEFAZ volta como **HTTP 201** com `status: erro_autorizacao`,
    e não como 422. O 422 é só para o que a Focus barra antes de ir à SEFAZ
    (schema, "Código CSC não configurado"). Quem chama tem de olhar o
    `status` do corpo, nunca só o código HTTP;
  - o cancelamento vale por 30 minutos depois da emissão.
"""

from odoo.addons.liber_nfe_focus.models.focus_client import (
    FocusClient, FocusValidationError)

# Status que o corpo da NFC-e devolve.
STATUS_AUTORIZADO = 'autorizado'
STATUS_ERRO = 'erro_autorizacao'
STATUS_CANCELADO = 'cancelado'
STATUS_ERRO_CANCELAMENTO = 'erro_cancelamento'
STATUS_DENEGADO = 'denegado'

# A NFC-e tem um ponto de venda esperando: o balcão não pode ficar um minuto
# parado porque a SEFAZ demora. Trinta segundos e a venda segue -- a nota
# fica com o erro registrado e se reemite depois, pela mesma referência.
TIMEOUT_BALCAO = 30


class FocusNfceClient(FocusClient):
    """Cliente da Focus com os caminhos da NFC-e."""

    def __init__(self, token, ambiente='homologacao', timeout=TIMEOUT_BALCAO,
                 session=None, verify=True):
        super().__init__(token, ambiente=ambiente, timeout=timeout,
                         session=session, verify=verify)

    def emitir_nfce(self, ref, payload):
        """POST /v2/nfce?ref=REF -- síncrono.

        A mesma `ref` reenviada não emite outra nota: a Focus devolve a que já
        existe. É a proteção contra cupom em dobro quando o balcão perde a
        resposta.
        """
        if not ref:
            raise FocusValidationError("A NFC-e precisa de uma referência (ref).")
        return self._request('POST', '/v2/nfce', params={'ref': ref},
                             body=payload)

    def consultar_nfce(self, ref, completa=True):
        """GET /v2/nfce/REF"""
        params = {'completa': 1} if completa else None
        return self._request('GET', '/v2/nfce/%s' % ref, params=params)

    def cancelar_nfce(self, ref, justificativa):
        """DELETE /v2/nfce/REF -- até 30 minutos depois da emissão."""
        texto = (justificativa or '').strip()
        if not 15 <= len(texto) <= 255:
            raise FocusValidationError(
                "A justificativa de cancelamento precisa ter de 15 a 255 "
                "caracteres (tem %d)." % len(texto))
        return self._request('DELETE', '/v2/nfce/%s' % ref,
                             body={'justificativa': texto})
