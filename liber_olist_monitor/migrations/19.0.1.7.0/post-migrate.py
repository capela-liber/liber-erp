# -*- coding: utf-8 -*-
"""Carga única: os pedidos que o Olist já deu como entregues e estão sem data.

O cron diário só olha a janela recente (60 dias por padrão). Os entregues mais
antigos sem data de entrega — o detalhe foi lido antes de o pacote chegar e
nunca mais — entram na fila uma vez, aqui. Quem lê é o cron de detalhe do
liber_olist, no ritmo da cota; a migração só marca.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        UPDATE olist_order
           SET detalhe_pendente = TRUE
         WHERE active
           AND data_entrega IS NULL
           AND situacao IN ('Enviado', 'Entregue')
           AND coalesce(detalhe_pendente, FALSE) = FALSE
    """)
    _logger.info("liber_olist_monitor: %s pedidos enviados/entregues sem "
                 "data de entrega entraram na fila de releitura.", cr.rowcount)
