# -*- coding: utf-8 -*-
import logging

from . import models

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Os chamados ABERTOS de compradores do Olist vão para os pedidos.
    Os resolvidos e fechados ficam onde estão (decisão do dono, 16/12/2026);
    o botão "Levar ao pedido" serve para eles, um a um."""
    abertos = env['liber.support.ticket'].search(
        [('stage_id.is_closed', '=', False)])
    levados = abertos.filtered('olist_order_id')
    for chamado in levados:
        pedido = chamado.olist_order_id
        chamado.action_levar_ao_pedido()
        _logger.info("SAC: chamado %s levado ao pedido Olist %s",
                     chamado.number, pedido.numero)
    _logger.info("SAC: %d chamado(s) aberto(s) levado(s) aos pedidos do Olist",
                 len(levados))
