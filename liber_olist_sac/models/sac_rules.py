# -*- coding: utf-8 -*-
"""As regras do SAC que se discutem com o dono, como funções puras.

Fora do ORM pelo mesmo motivo do `monitor_rules`: achar o pedido de um
e-mail e contar dias úteis são decisões, e decisão se testa sem banco.
"""
import re
from datetime import date, timedelta

# Número de pedido tem pelo menos 3 dígitos: "2" ou "15" no assunto são
# quantidade de livros, não pedido.
_NUMERO = re.compile(r'(?<![\d/.,-])(\d{3,20})(?![\d/.,-])')
# No CORPO, número solto é perigoso (CEP, telefone, ISBN, CPF): só vale o que
# vem logo depois de uma palavra que o anuncia.
_NUMERO_ANUNCIADO = re.compile(
    r'(?:pedido|encomenda|compra|venda|n[ºo°]|n\.|#)\s*'
    r'(?:n[ºo°.]?\s*|número\s*|numero\s*|:|#|-)*\s*(\d{3,20})',
    re.IGNORECASE)


def numeros_citados(assunto, corpo):
    """Os números de pedido que o e-mail cita, sem repetição, assunto primeiro.

    Do assunto vale qualquer número de 3+ dígitos que não seja pedaço de data,
    valor ou código maior ("12/12/2026", "R$ 120,00"). Do corpo, só o que
    vem anunciado ("pedido 1234", "nº 1234", "#1234").
    """
    vistos = []
    for texto, regra in ((assunto or '', _NUMERO),
                         (corpo or '', _NUMERO_ANUNCIADO)):
        for numero in regra.findall(texto):
            if numero not in vistos:
                vistos.append(numero)
    return vistos


def escolhe_pedido(candidatos):
    """Entre os pedidos do mesmo comprador, o que o e-mail mais provavelmente
    é sobre.

    `candidatos` é uma lista de tuplas ``(id, em_andamento, data_pedido)``.
    Vence o pedido em andamento mais recente; sem nenhum em andamento, o mais
    recente de todos. Quem escreve ao SAC escreve sobre o que ainda não
    chegou — e, se escreve sobre um entregue, é o último que comprou.
    """
    if not candidatos:
        return False
    abertos = [c for c in candidatos if c[1]]
    lista = abertos or candidatos
    lista = sorted(lista, key=lambda c: (c[2] or date.min, c[0]),
                   reverse=True)
    return lista[0][0]


def soma_dias_uteis(inicio, dias):
    """A data que fica `dias` dias úteis (segunda a sexta) depois de `inicio`.

    Zero dias é o próprio dia — ou, caindo num fim de semana, a segunda seguinte:
    nada sai da casa no sábado. Sem feriados, como no `monitor_rules`.
    """
    if not inicio:
        return False
    dia = inicio
    while dia.weekday() >= 5:
        dia += timedelta(days=1)
    restam = max(int(dias or 0), 0)
    while restam:
        dia += timedelta(days=1)
        if dia.weekday() < 5:
            restam -= 1
    return dia



def prazo_por_extenso(dias):
    """O prazo como o cliente lê no e-mail, depois de "A previsão é":
    0 → "para hoje", 1 → "de 1 dia útil", 3 → "de 3 dias úteis"."""
    dias = max(int(dias or 0), 0)
    if not dias:
        return "para hoje"
    return "de 1 dia útil" if dias == 1 else "de %d dias úteis" % dias
