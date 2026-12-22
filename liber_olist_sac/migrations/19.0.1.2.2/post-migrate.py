# -*- coding: utf-8 -*-
"""Os modelos do SAC deixam de mostrar "D+2" ao cliente: o prazo vai por
extenso ("de 2 dias úteis"), lido de sac_previsao_texto. Os registros são
noupdate, então a troca é feita aqui, por substituição de texto: preserva
qualquer edição que a casa tenha feito no resto do corpo.

body_html é jsonb (uma versão por idioma): no texto do jsonb as aspas do
atributo aparecem escapadas, daí o \\" no trecho procurado."""

VELHO = 'D+<t t-out=\\"object.sac_previsao_efetiva_dias\\"/>'
NOVO = '<t t-out=\\"object.sac_previsao_texto\\"/>'


def migrate(cr, version):
    cr.execute("""
        UPDATE mail_template
           SET body_html = replace(body_html::text, %s, %s)::jsonb
         WHERE olist_sac
           AND body_html::text LIKE %s
    """, (VELHO, NOVO, '%' + VELHO.replace('\\', '\\\\') + '%'))
