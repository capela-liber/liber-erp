# -*- coding: utf-8 -*-
from odoo import fields, models

from .focus_nfse_client import FocusNfseClient

# São Paulo/SP. É o único município da casa hoje, e o default não amarra
# ninguém: o campo é editável por empresa.
IBGE_SAO_PAULO = '3550308'


class ResCompany(models.Model):
    _inherit = 'res.company'

    nfse_inscricao_municipal = fields.Char(
        string='Inscrição municipal',
        help="Inscrição municipal do prestador (em São Paulo, o CCM). Vai em "
             "toda NFS-e. Precisa ser a mesma cadastrada no painel da Focus.")
    nfse_codigo_municipio = fields.Char(
        string='Município da NFS-e (IBGE)', default=IBGE_SAO_PAULO, size=7,
        help="Código IBGE de 7 dígitos do município onde a empresa emite a "
             "nota de serviço. São Paulo é 3550308.")
    nfse_item_lista_servico = fields.Char(
        string='Código do serviço (padrão)',
        help="Código do serviço na tabela da prefeitura, usado quando o "
             "produto não tem o seu. Em São Paulo, 3158 é redação, edição, "
             "revisão e tradução.")
    nfse_aliquota = fields.Float(
        string='Alíquota do ISS (%) padrão', digits=(5, 2),
        help="Em percentual (5 = 5%). Usada quando o produto não tem a sua. "
             "Em São Paulo a prefeitura calcula o ISS pelo código do serviço; "
             "a alíquota entra na nota como informação.")
    nfse_ibs_cbs_classificacao = fields.Char(
        string='Classificação IBS/CBS (cClassTrib)', size=6,
        help="Reforma tributária, 6 dígitos. 000001 = tributação integral. "
             "Padrão da empresa; o produto pode ter o seu.")
    nfse_codigo_nbs = fields.Char(
        string='Código NBS (padrão)', size=9,
        help="Nomenclatura Brasileira de Serviços, 9 dígitos. Padrão da "
             "empresa; o produto pode ter o seu.")
    nfse_codigo_indicador_operacao = fields.Char(
        string='Indicador da operação (cIndOp)', size=6,
        help="Reforma tributária, 6 dígitos: indica onde o serviço é "
             "consumido, pela tabela nacional.")
    nfse_regime_especial = fields.Selection(
        selection=[
            ('1', 'Microempresa municipal'),
            ('2', 'Estimativa'),
            ('3', 'Sociedade de profissionais'),
            ('4', 'Cooperativa'),
            ('5', 'MEI - Simples Nacional'),
            ('6', 'ME/EPP - Simples Nacional'),
        ], string='Regime especial de tributação',
        help="Deixe vazio se a empresa não tem regime especial no município.")

    def _nfse_optante_simples(self):
        """Simples Nacional sai do regime da NF-e (1 = Simples, 2 = excesso)."""
        self.ensure_one()
        return self.sudo().focus_regime_tributario in ('1', '2')

    def _nfse_client(self):
        self.ensure_one()
        return FocusNfseClient(self._focus_token(),
                               ambiente=self.sudo().focus_ambiente)
