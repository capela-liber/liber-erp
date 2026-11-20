# -*- coding: utf-8 -*-
"""A "Venda diária" para quem está na praça (14/11/2026).

O relatório do núcleo lê `account.payment` da sessão só para mostrar o
dinheiro contado. A equipe da feira não lê contabilidade, e não vai ler: a
leitura de `account.payment` não tem regra por caixa e abriria os pagamentos
da empresa inteira. O supervisor fechava o caixa, apertava "Venda diária" e
levava Erro de acesso -- sem nenhuma razão de negócio, porque os números são
os do caixa que ele mesmo está fechando.

Então o relatório roda como sistema para a equipe, com uma porteira: só
sessões e caixas que a pessoa JÁ enxerga pelas regras dela (o supervisor, os
do evento dele; a atendente, o dela). Pedido sem sessão nem caixa -- "todas
as vendas do dia" -- segue o caminho normal, para não virar janela para a
venda da casa.
"""
from odoo import api, models


class ReportSaleDetails(models.AbstractModel):
    _inherit = 'report.point_of_sale.report_saledetails'

    @api.model
    def get_sale_details(self, date_start=False, date_stop=False,
                         config_ids=False, session_ids=False, **kwargs):
        usuario = self.env.user
        equipe = not self.env.su \
            and usuario.has_group('liber_fairs_pos.group_fair_cashier') \
            and not usuario.has_group('account.group_account_invoice')
        if equipe and (session_ids or config_ids):
            if session_ids:
                self.env['pos.session'].browse(session_ids).check_access('read')
            if config_ids:
                self.env['pos.config'].browse(config_ids).check_access('read')
            self = self.sudo()  # noqa: PLW0642
        return super(ReportSaleDetails, self).get_sale_details(
            date_start=date_start, date_stop=date_stop,
            config_ids=config_ids, session_ids=session_ids, **kwargs)
