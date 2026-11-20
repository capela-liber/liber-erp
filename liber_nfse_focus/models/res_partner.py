# -*- coding: utf-8 -*-
import unicodedata

from odoo import fields, models

from .res_company import IBGE_SAO_PAULO


def _sem_acento(texto):
    texto = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in texto if not unicodedata.combining(c)).strip().lower()


class ResPartner(models.Model):
    _inherit = 'res.partner'

    nfse_codigo_municipio = fields.Char(
        string='Município (IBGE)', size=7,
        help="Código IBGE de 7 dígitos do município, para a nota de serviço. "
             "Vazio em São Paulo/SP é deduzido (3550308).")
    nfse_inscricao_municipal = fields.Char(
        string='Inscrição municipal',
        help="Inscrição municipal do cliente, quando ele tem e quer na nota "
             "de serviço.")

    def _nfse_codigo_municipio_efetivo(self):
        """O código do campo; vazio e São Paulo/SP, o de São Paulo."""
        self.ensure_one()
        if self.nfse_codigo_municipio:
            return self.nfse_codigo_municipio
        if (self.state_id.code == 'SP'
                and _sem_acento(self.city) == 'sao paulo'):
            return IBGE_SAO_PAULO
        return ''
