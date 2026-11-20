# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    nfse_item_lista_servico = fields.Char(
        string='Código do serviço (NFS-e)', company_dependent=True,
        help="Código do serviço na tabela da prefeitura (em São Paulo, 3158 = "
             "redação, edição, revisão). Vazio usa o padrão da empresa.")
    nfse_aliquota = fields.Float(
        string='Alíquota do ISS (%)', digits=(5, 2), company_dependent=True,
        help="Em percentual. Vazio usa o padrão da empresa.")
    nfse_codigo_nbs = fields.Char(
        string='Código NBS (NFS-e)', company_dependent=True,
        help="Nomenclatura Brasileira de Serviços, 9 dígitos. Vazio usa o "
             "padrão da empresa.")
    nfse_ibs_cbs_classificacao = fields.Char(
        string='Classificação IBS/CBS (NFS-e)', company_dependent=True,
        help="cClassTrib, 6 dígitos. Vazio usa o padrão da empresa.")
