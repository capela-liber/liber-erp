# -*- coding: utf-8 -*-
"""O cliente da Focus, com os verbos da NFS-e municipal.

Herda o transporte do liber_nfe_focus (Basic auth com o token do emitente,
tradução de 400/401/403/404/422 em exceção legível) e acrescenta só os
caminhos `/v2/nfse`. O token e o ambiente são os mesmos da NF-e: é a mesma
empresa na Focus, com a NFS-e habilitada no cadastro dela.

    POST   /v2/nfse?ref=REF        emite (assíncrono: 201/202, processando)
    GET    /v2/nfse/REF            consulta
    DELETE /v2/nfse/REF            cancela (JSON com justificativa, 15 a 255)
"""
import requests

from odoo.addons.liber_nfe_focus.models.focus_client import (
    FocusClient, FocusError,
)


class FocusNfseClient(FocusClient):

    def emitir_nfse(self, ref, payload):
        return self._request('POST', '/v2/nfse', params={'ref': ref}, body=payload)

    def consultar_nfse(self, ref):
        return self._request('GET', '/v2/nfse/%s' % ref)

    def cancelar_nfse(self, ref, justificativa):
        justificativa = (justificativa or '').strip()
        if not 15 <= len(justificativa) <= 255:
            raise FocusError(
                "A justificativa do cancelamento precisa ter de 15 a 255 "
                "caracteres (tem %s)." % len(justificativa))
        return self._request('DELETE', '/v2/nfse/%s' % ref,
                             body={'justificativa': justificativa})

    def baixar_documento(self, caminho):
        """XML ou PDF da nota.

        Caminho relativo é da Focus e leva o token. URL absoluta de fora da
        Focus (o PDF da NFS-e mora num bucket) vai SEM credencial: mandar
        Basic auth para o armazenamento de terceiros é vazar o token, e alguns
        recusam a requisição por ter dois mecanismos de autenticação.
        """
        if not caminho:
            return None
        if not caminho.startswith('http') or 'focusnfe.com.br' in caminho:
            return self.baixar(caminho)
        try:
            response = self.session.request(
                'GET', caminho, timeout=self.timeout, verify=self.verify)
        except requests.RequestException as exc:
            raise FocusError("Falha ao baixar %s: %s" % (caminho, exc)) from exc
        if response.status_code != 200:
            raise FocusError(
                "Falha ao baixar %s (HTTP %s)." % (caminho, response.status_code),
                status_code=response.status_code)
        return response.content
