# -*- coding: utf-8 -*-
"""A lista "Autores" nasceu presa à empresa ativa na instalação (o Odoo
carimba a empresa atual na lista de preço, e o XML não dizia "global") --
no prod, à Edlab Press. Na fatura não atrapalhava (as porcentagens são
lidas direto da lista), mas num pedido de venda da Hedra ela não podia ser
escolhida. O registro é noupdate, então o XML corrigido não o alcança:
solta-se aqui."""


def migrate(cr, version):
    cr.execute("""
        UPDATE product_pricelist SET company_id = NULL
         WHERE id IN (SELECT res_id FROM ir_model_data
                       WHERE module = 'liber_copyright_contracts_author_purchase'
                         AND name = 'pricelist_authors'
                         AND model = 'product.pricelist')
           AND company_id IS NOT NULL
    """)
