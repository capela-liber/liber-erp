# -*- coding: utf-8 -*-
"""O VIP deixou de ser uma coluna do contato e virou "VIP em quais empresas".

O campo antigo era guardado; o novo é calculado pela empresa de quem olha. O
Odoo não apaga coluna de campo que deixou de ser guardado, e ela ficaria no
banco dizendo o VIP sem empresa. Sai aqui.
"""


def migrate(cr, version):
    cr.execute("ALTER TABLE res_partner DROP COLUMN IF EXISTS olist_vip")
