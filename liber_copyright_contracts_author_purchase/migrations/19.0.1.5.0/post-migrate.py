# -*- coding: utf-8 -*-
"""As REGRAS da lista "Autores" também guardam a empresa (company_id
calculado e gravado a partir da lista). A 19.0.1.4.0 soltou a lista por
SQL, sem recalcular as regras: elas seguiram presas à Edlab Press, e quem
abria a lista na Hedra a via vazia (regra de empresa do Odoo). Idempotente:
solta a lista (bancos que não rodaram a 1.4.0) e as regras dela."""


def migrate(cr, version):
    cr.execute("""
        SELECT res_id FROM ir_model_data
         WHERE module = 'liber_copyright_contracts_author_purchase'
           AND name = 'pricelist_authors' AND model = 'product.pricelist'
    """)
    row = cr.fetchone()
    if not row:
        return
    cr.execute("UPDATE product_pricelist SET company_id = NULL WHERE id = %s", (row[0],))
    cr.execute("""UPDATE product_pricelist_item SET company_id = NULL
                   WHERE pricelist_id = %s AND company_id IS NOT NULL""", (row[0],))
