# -*- coding: utf-8 -*-


def post_init_hook(env):
    """Os caixas e as vendas que já existiam ganham o canal da feira.

    A ponte chegou depois das primeiras feiras: sem isto, só a feira
    seguinte apareceria por canal, e as que motivaram a ponte (USP,
    25-29/11/2026) ficariam em "Nenhum".
    """
    env['event.fair']._carimbar_canal_nos_caixas()
