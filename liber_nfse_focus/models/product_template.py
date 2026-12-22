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

    def _nfse_e_servico(self):
        """Serviço PARA A NOTA: sai em NFS-e, e não em NF-e.

        O `type` da ficha é logística, não fisco. Ebook e audiobook são
        `service` só para o pedido não abrir entrega (regra do
        liber_metabooks_integration, 27/09/2026); para a nota são livro, imune,
        e a casa os fatura em NF-e 5101 desde 2019. Em 13/11/2026 este módulo
        leu o `type` como fisco, e a fatura mensal da Bookwire perdeu o botão
        Emitir NFe e ganhou o Emitir NFS-e.

        O tipo de livro só existe quando o liber_metabooks_integration está
        instalado; este módulo não depende dele, então perguntamos ao registro.
        """
        self.ensure_one()
        if self.type != 'service':
            return False
        e_digital = getattr(self, '_metabooks_is_digital', None)
        return not (e_digital and e_digital())
