# -*- coding: utf-8 -*-
"""A regra do acompanhamento, como função pura.

Fica fora do ORM de propósito: é a parte que se discute com o dono (o que é
"saiu", o que é "atrasado") e que se testa sem banco. O modelo só junta os
dados do pedido e chama `classifica`.

A regra NÃO se apoia na situação do Olist para saber se o pacote saiu. A
auditoria mostrou o porquê: centenas de pedidos marcados
"Aprovado" já tinham rastreio, e o próprio Olist devolve "Aprovado" para um
pedido que já foi "Faturado". Da situação só se aproveitam os três estados
que ela não desdiz: "Cancelado", "Entregue" e "Não entregue" — e "Em
aberto", que separa quem ainda não pagou.
"""
from datetime import timedelta

AGUARDANDO_PAGAMENTO = 'aguardando_pagamento'
PAGO_SEM_NOTA = 'pago_sem_nota'
NOTA_SEM_PACOTE = 'nota_sem_pacote'
SAIU_PARCIAL = 'saiu_parcial'
SAIU = 'saiu'
NAO_ENTREGUE = 'nao_entregue'
ENTREGUE = 'entregue'
CANCELADO = 'cancelado'
FORA = 'fora'

ETAPAS = [
    (AGUARDANDO_PAGAMENTO, "Aguardando pagamento"),
    (PAGO_SEM_NOTA, "Pago, sem nota"),
    (NOTA_SEM_PACOTE, "Com nota, sem baixa"),
    (SAIU_PARCIAL, "Saiu parcial (backorder)"),
    (SAIU, "Saiu, sem confirmação"),
    (NAO_ENTREGUE, "Não entregue"),
    (ENTREGUE, "Entregue"),
    (CANCELADO, "Cancelado"),
    (FORA, "Fora"),
]
# SAIU fica de fora: pacote que saiu da casa é trabalho fechado, só não
# consumado — falta a confirmação, que não depende de quem embala (decisão do
# dono, 12/12/2026).
# SAIU_PARCIAL fica DENTRO: parte saiu, mas a casa ainda deve livro ao cliente
# (backorder aberta; decisão do dono, 14/12/2026, de despachar mesmo faltando).
EM_ANDAMENTO = (AGUARDANDO_PAGAMENTO, PAGO_SEM_NOTA, NOTA_SEM_PACOTE,
                SAIU_PARCIAL, NAO_ENTREGUE)


def dias_corridos(inicio, hoje):
    """Dias de calendário entre duas datas; nunca negativo."""
    if not inicio or not hoje:
        return 0
    return max((hoje - inicio).days, 0)


def dias_uteis(inicio, hoje):
    """Dias úteis (segunda a sexta) DEPOIS de `inicio`, até `hoje` inclusive.

    Sem feriados: o protótipo não tem calendário da casa. Nota emitida na
    sexta e olhada na segunda conta 1 — o fim de semana não pesa contra quem
    embala.
    """
    if not inicio or not hoje or hoje <= inicio:
        return 0
    total = 0
    dia = inicio + timedelta(days=1)
    while dia <= hoje:
        if dia.weekday() < 5:
            total += 1
        dia += timedelta(days=1)
    return total


def classifica(situacao, tem_nota, entrega, hoje, data_pedido=None,
               data_faturamento=None, data_validacao=None, data_entrega=None,
               prazo_nota=1, prazo_pacote=1, prazo_entrega=10,
               prazo_backorder=10):
    """Etapa do pedido pelas provas, a data em que entrou nela e o atraso.

    `entrega` é o resumo das saídas da casa ligadas ao pedido:
    'validada' (todas as não canceladas concluídas), 'parcial' (uma saiu e a
    backorder dela está por validar), 'aberta' (existe alguma por validar),
    'cancelada' (todas canceladas) ou False (nenhuma).

    Devolve um dicionário com `etapa`, `desde`, `dias` e `atrasado`.
    """
    situacao = (situacao or '').strip()
    if entrega not in ('validada', 'parcial', 'aberta', 'cancelada', False,
                       None):
        raise ValueError("Resumo de entrega desconhecido: %r" % (entrega,))

    def resposta(etapa, desde=None, dias=0, atrasado=False):
        return {'etapa': etapa, 'desde': desde or False, 'dias': dias,
                'atrasado': atrasado}

    if situacao == 'Cancelado':
        return resposta(CANCELADO)
    if situacao == 'Entregue' or data_entrega:
        return resposta(ENTREGUE, data_entrega or data_pedido)
    if situacao == 'Não entregue':
        # Voltou ou extraviou: não há prazo a esperar, alguém tem de agir.
        return resposta(NAO_ENTREGUE, data_pedido,
                        dias_corridos(data_pedido, hoje), True)
    if entrega == 'cancelada':
        # Entrega da casa cancelada sem "Entregue": é o legado de antes de
        # julho de 2026 (as entregas canceladas em lote). Não é fila de hoje.
        return resposta(FORA)
    if entrega == 'parcial':
        # Despachado com falta: o relógio é o da parte que saiu, e o prazo é
        # o da backorder, próprio da conta - o cliente já recebeu algo e
        # espera o resto.
        desde = data_validacao or data_faturamento or data_pedido
        dias = dias_corridos(desde, hoje)
        return resposta(SAIU_PARCIAL, desde, dias, dias > prazo_backorder)
    if entrega == 'validada':
        desde = data_validacao or data_faturamento or data_pedido
        dias = dias_corridos(desde, hoje)
        return resposta(SAIU, desde, dias, dias > prazo_entrega)
    if tem_nota:
        desde = data_faturamento or data_pedido
        dias = dias_uteis(desde, hoje)
        return resposta(NOTA_SEM_PACOTE, desde, dias, dias > prazo_pacote)
    dias = dias_corridos(data_pedido, hoje)
    if situacao == 'Em aberto':
        return resposta(AGUARDANDO_PAGAMENTO, data_pedido, dias)
    return resposta(PAGO_SEM_NOTA, data_pedido, dias, dias > prazo_nota)


# --------------------------------------------------------------------------
# Gravidade: a mesma fila, vista por quem comprou.
#
# A etapa responde "onde está o pedido na casa". Quem atende precisa de outra
# pergunta: "quem está mais perto de reclamar?" (pedido do dono, 12/12/2026:
# "o que dá mais raiva no cliente"). O relógio do cliente começa na COMPRA,
# não na etapa — pagar e ficar uma semana sem o pacote sair é o pior caso,
# tenha a nota sido emitida ou não.
# --------------------------------------------------------------------------
CRITICO = '1_critico'
ALERTA = '2_alerta'
NO_PRAZO = '3_no_prazo'
AGUARDANDO_CLIENTE = '4_aguardando_cliente'
SEM_CONFIRMACAO = '5_sem_confirmacao'
ENCERRADO = '6_encerrado'

# As chaves levam número na frente porque o Odoo ordena os grupos de um campo
# Selection pela CHAVE guardada, em ordem alfabética — sem isso "Aguardando o
# cliente" abriria a tela acima de "Crítico" (o teste pegou).
GRAVIDADES = [
    (CRITICO, "Crítico"),
    (ALERTA, "Alerta"),
    (NO_PRAZO, "No prazo"),
    (AGUARDANDO_CLIENTE, "Aguardando o cliente"),
    (SEM_CONFIRMACAO, "Fechado, sem confirmação"),
    (ENCERRADO, "Encerrado"),
]


# A cor do cartão no quadro (kanban) é a GRAVIDADE — o mesmo vermelho,
# laranja, verde e azul das etiquetas da lista (pedido do dono, 15/12/2026:
# "ver o estado de maneira visual"). Os números são os índices da paleta de
# cores do Odoo. Fechado sem confirmação e Encerrado ficam sem cor: trabalho
# da casa terminado não disputa atenção com o que está aberto.
COR_SEM, COR_VERMELHO, COR_LARANJA, COR_AZUL, COR_VERDE = 0, 1, 2, 4, 10
CORES = {
    CRITICO: COR_VERMELHO,
    ALERTA: COR_LARANJA,
    NO_PRAZO: COR_VERDE,
    AGUARDANDO_CLIENTE: COR_AZUL,
}


def cor(nivel):
    """Índice de cor do Odoo para a gravidade; 0 quando não há o que pintar."""
    return CORES.get(nivel or '', COR_SEM)

def gravidade(etapa, atrasado, dias, espera, especial=False,
              tem_rastreio=True, prazo_entrega=10, critico_espera=7,
              critico_backorder=20,
              bonificacao=False):
    """Nível de urgência do pedido para o atendimento, e o motivo em uma linha.

    `dias` é o tempo na etapa; `espera` são os dias desde a compra.
    Devolve `(nivel, motivo)`.
    """
    if etapa in (ENTREGUE, CANCELADO, FORA):
        return ENCERRADO, False
    if etapa == AGUARDANDO_PAGAMENTO:
        return AGUARDANDO_CLIENTE, "Pedido feito há %d dias, sem pagamento" % espera
    if etapa == NAO_ENTREGUE:
        return CRITICO, "O pacote voltou ou não foi entregue"
    if etapa == SAIU_PARCIAL:
        # Expedido em parte é menos preocupante (dono, 14/12/2026): o relógio
        # é o do despacho, não o da compra. Mas backorder esquecida não pode
        # ficar em Alerta para sempre - daí o teto, também da conta (0 =
        # nunca vira Crítico).
        motivo = "Saiu parcial há %d dias; backorder aberta, falta enviar o resto" % dias
        if critico_backorder and dias >= critico_backorder:
            return CRITICO, motivo
        return (ALERTA if atrasado else NO_PRAZO), motivo

    if etapa in (PAGO_SEM_NOTA, NOTA_SEM_PACOTE):
        oque = ("sem nota" if etapa == PAGO_SEM_NOTA
                else "com nota e sem baixa da expedição")
        # Bonificação é livro dado: ninguém pagou, e a frase não pode dizer
        # que pagou.
        inicio = "Bonificação há %d dias" if bonificacao else "Pagou há %d dias"
        motivo = (inicio + ", %s") % (espera, oque)
        if espera >= critico_espera:
            return CRITICO, motivo
        if especial and atrasado:
            return CRITICO, motivo + " (pedido especial)"
        if atrasado:
            return ALERTA, motivo
        if especial:
            return ALERTA, motivo + " (pedido especial)"
        return NO_PRAZO, motivo

    # SAIU: fechado, mas não consumado. Com a regra antiga (crítico depois do
    # dobro do prazo) a tela abria com dezenas de "críticos" que eram
    # pacotes já entregues: o Olist pode deixar o
    # pedido em "Aprovado" para sempre. A falta
    # de confirmação é do Olist — ou da nossa releitura, que só olha pedidos
    # dos últimos 7 dias —, não de quem embalou. Quem quiser caçar extravio
    # tem o filtro "Fora do prazo" dentro deste grupo.
    return SEM_CONFIRMACAO, (
        "Saiu há %d dias; a entrega não foi confirmada pelo Olist" % dias)
