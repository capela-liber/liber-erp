# -*- coding: utf-8 -*-
"""Cliente VIP: quem já fez, um dia, uma compra especial pelo Olist.

Pedido do dono (12/12/2026): uma faixa "VIP" no contato de quem comprou mais
de R$ 600 de uma vez, e um jeito de filtrar isso em Contatos. A régua é a
MESMA do pedido especial do acompanhamento — o limite da conta Olist, com ou
sem frete conforme a conta —, para a casa não ter dois números para a mesma
ideia.
"""
from odoo import api, fields, models

# Compra que não se consumou não faz VIP: carrinho em aberto e cancelado.
SEM_COMPRA = ('Em aberto', 'Cancelado')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    olist_order_ids = fields.One2many(
        'olist.order', 'partner_id', string="Pedidos do Olist")
    # O contato é do grupo inteiro; a compra é de UMA empresa. Guardar um
    # "sim/não" no contato mostrava o VIP de uma empresa a quem estava na
    # outra. Guarda-se
    # então EM QUAIS empresas ele é VIP, e o "sim/não" da tela se resolve
    # pelas empresas em que o usuário está.
    olist_vip_company_ids = fields.Many2many(
        'res.company', 'res_partner_olist_vip_company_rel',
        'partner_id', 'company_id', string="VIP nas empresas",
        compute='_compute_olist_vip_company_ids', store=True)
    olist_vip = fields.Boolean(
        "VIP", compute='_compute_olist_vip', search='_search_olist_vip',
        help="Já fez, numa das empresas em que você está, pelo menos uma "
             "compra paga pelo Olist com valor igual ou acima do limite de "
             "pedido especial da conta (R$ 600 por padrão). Uma vez VIP, "
             "continua VIP — salvo se a compra for cancelada.")

    @api.depends('olist_order_ids.monitor_especial',
                 'olist_order_ids.situacao', 'olist_order_ids.active',
                 'olist_order_ids.company_id')
    def _compute_olist_vip_company_ids(self):
        for partner in self:
            # sudo: a lista de empresas não pode depender de quem recalcula.
            pedidos = partner.sudo().olist_order_ids.filtered(
                lambda o: o.monitor_especial
                and (o.situacao or '') not in SEM_COMPRA)
            partner.olist_vip_company_ids = pedidos.company_id

    @api.depends('olist_vip_company_ids')
    @api.depends_context('allowed_company_ids')
    def _compute_olist_vip(self):
        empresas = self.env.companies
        for partner in self:
            partner.olist_vip = bool(
                partner.sudo().olist_vip_company_ids & empresas)

    def _search_olist_vip(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise NotImplementedError(
                "VIP só se busca por verdadeiro ou falso.")
        vip = [('olist_vip_company_ids', 'in', self.env.companies.ids)]
        if (operator == '=') == value:
            return vip
        return ['!'] + vip
