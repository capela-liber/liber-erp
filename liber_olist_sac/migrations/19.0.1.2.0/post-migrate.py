# -*- coding: utf-8 -*-
"""Os modelos do SAC passam a ler a previsão EFETIVA (a gravada ou o padrão
da conta). Os registros são noupdate, então a troca é feita aqui, por
substituição de texto: preserva qualquer edição que a casa tenha feito no
resto do corpo."""

TROCAS = (
    ('object.sac_previsao_dias', 'object.sac_previsao_efetiva_dias'),
    ('object.sac_previsao_data', 'object.sac_previsao_efetiva_data'),
)


def migrate(cr, version):
    for velho, novo in TROCAS:
        cr.execute("""
            UPDATE mail_template
               SET body_html = replace(body_html::text, %s, %s)::jsonb
             WHERE olist_sac
               AND body_html::text LIKE %s
               AND body_html::text NOT LIKE %s
        """, (velho, novo, '%' + velho + '%', '%' + novo + '%'))
