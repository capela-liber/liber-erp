# -*- coding: utf-8 -*-
"""Monta o JSON da NFC-e (modelo 65) no formato da Focus. Sem Odoo.

A regra fiscal do item -- CST, cBenef, IBS/CBS, o arredondamento que a SEFAZ
confere -- é a MESMA da NF-e 55 e mora em `liber_nfe_focus.nfe_payload`.
Aqui se reaproveita `build_item` e só se acrescenta o que a NFC-e tem de
próprio:

  - o cabeçalho é curto. Vai só o `cnpj_emitente`: endereço, IE e regime do
    emitente a Focus tira do cadastro dela, onde também mora o CSC;
  - o comprador é opcional. Sem CPF, a nota sai sem destinatário -- é o caso
    comum do balcão;
  - presença é sempre 1 (presencial), destino 1 (interna), frete 9 (sem
    frete): é a venda feita no balcão, entregue na mão;
  - a NFC-e NÃO aceita item negativo. O desconto global do PDV (`pos_discount`)
    chega como uma linha de valor negativo, e tem de ser rateado entre os
    itens como `valor_desconto`, que é o que o cupom conhece;
  - o pagamento é o que entrou no caixa, por forma, sem o troco.

Os campos são os documentados em doc.focusnfe.com.br/reference/emitir_nfce
(consultado em 19/11/2026).
"""

from decimal import Decimal, ROUND_DOWN

from odoo.addons.liber_nfe_focus.models import nfe_payload
from odoo.addons.liber_nfe_focus.models.nfe_payload import (
    abater_excesso, money, only_digits, texto)

PRESENCA_PRESENCIAL = 1
DESTINO_INTERNA = 1
FRETE_SEM = 9
NATUREZA_PADRAO = 'Venda ao consumidor'

# tPag da SEFAZ. 17 é o PIX (NT 2020.006); 99 ("outros") exige descrição e
# por isso não é oferecido como padrão de nada.
FORMA_DINHEIRO = '01'
FORMA_CREDITO = '03'
FORMA_DEBITO = '04'
FORMA_PIX = '17'
FORMAS_CARTAO = (FORMA_CREDITO, FORMA_DEBITO)

# tipo_integracao: 1 = a maquininha conversa com o sistema (exige credenciadora
# e autorização); 2 = não integrado. A InfinitePay entra digitada no PDV, que
# é o caso 2 -- declarar 1 sem o número de autorização é rejeição.
INTEGRACAO_NAO_INTEGRADO = '2'

CAMPOS_OBRIGATORIOS = (
    'cnpj_emitente', 'data_emissao', 'presenca_comprador', 'modalidade_frete',
    'local_destino', 'natureza_operacao', 'items', 'formas_pagamento',
)
CAMPOS_OBRIGATORIOS_ITEM = (
    'numero_item', 'codigo_ncm', 'codigo_produto', 'descricao',
    'quantidade_comercial', 'quantidade_tributavel', 'cfop',
    'valor_unitario_comercial', 'valor_unitario_tributavel', 'valor_bruto',
    'unidade_comercial', 'unidade_tributavel', 'icms_origem',
    'icms_situacao_tributaria',
)

CENTAVO = Decimal('0.01')


def _dec(valor):
    return Decimal(str(valor or 0))


def ratear_desconto(itens, desconto):
    """Distribui um desconto global entre os itens, proporcional ao líquido.

    Cada item tem `valor_bruto` e, opcionalmente, `valor_desconto` próprio. O
    rateio soma ao desconto que o item já tem e nunca passa do bruto -- um
    item não pode sair com valor negativo. A sobra de centavos vai para os
    itens do fim, que é onde o comércio põe a sobra do arredondamento.

    Devolve uma lista nova; a de entrada não é tocada. Desconto maior que o
    total líquido dos itens é erro de quem chamou, e levanta ValueError: um
    cupom que dá mais desconto do que vende não existe.
    """
    itens = [dict(i) for i in itens]
    desconto = _dec(desconto).quantize(CENTAVO)
    if desconto <= 0:
        return itens

    liquidos = [_dec(i.get('valor_bruto')) - _dec(i.get('valor_desconto'))
                for i in itens]
    total = sum(liquidos, Decimal(0))
    if desconto > total:
        raise ValueError(
            "Desconto de %s maior que o total dos itens (%s)." % (desconto, total))

    distribuido = Decimal(0)
    partes = []
    for liquido in liquidos:
        parte = (desconto * liquido / total).quantize(CENTAVO, rounding=ROUND_DOWN)
        partes.append(parte)
        distribuido += parte

    # Os centavos que o arredondamento para baixo deixou, do fim para o começo,
    # só em item que ainda tem valor para absorver.
    sobra = desconto - distribuido
    indice = len(partes) - 1
    while sobra > 0 and indice >= 0:
        folga = liquidos[indice] - partes[indice]
        if folga > 0:
            acrescimo = min(folga, sobra)
            partes[indice] += acrescimo
            sobra -= acrescimo
        indice -= 1

    for item, parte in zip(itens, partes):
        if parte:
            item['valor_desconto'] = money(_dec(item.get('valor_desconto')) + parte)
    return itens


def formas_de_pagamento(pagamentos, total):
    """Agrupa os pagamentos por forma e casa a soma com o total da nota.

    :param pagamentos: lista de {'forma': '01', 'valor': 10.0}. O troco já
        tem de vir descontado do dinheiro -- é o que ficou no caixa.
    :param total: o valor da nota.

    Valor zero ou negativo cai fora (estorno de pagamento dentro da mesma
    venda). O excedente sobre o total, o centavo do arredondamento, sai do
    último pagamento, como na NF-e: a SEFAZ rejeita pagamento maior que a
    nota sem troco declarado (866).
    """
    por_forma = {}
    ordem = []
    for pagamento in pagamentos or []:
        forma = pagamento.get('forma')
        valor = _dec(pagamento.get('valor'))
        if not forma or valor <= 0:
            continue
        if forma not in por_forma:
            ordem.append(forma)
            por_forma[forma] = Decimal(0)
        por_forma[forma] += valor

    formas = []
    for forma in ordem:
        linha = {'forma_pagamento': forma,
                 'valor_pagamento': money(por_forma[forma])}
        if forma in FORMAS_CARTAO:
            linha['tipo_integracao'] = INTEGRACAO_NAO_INTEGRADO
        formas.append(linha)
    return abater_excesso(formas, 'valor_pagamento', total)


def build_payload(nota, emitente, itens, pagamentos, desconto_global=0,
                  destinatario=None, homologacao=False):
    """O JSON completo da NFC-e.

    :param nota: data_emissao (ISO 8601 com fuso), natureza_operacao,
        informacoes_adicionais.
    :param emitente: cnpj e regime_tributario. O resto vem do cadastro na Focus.
    :param itens: dicionários no formato de `nfe_payload.build_item`.
    :param pagamentos: ver `formas_de_pagamento`.
    :param desconto_global: valor POSITIVO a ratear entre os itens.
    :param destinatario: None, ou {'nome', 'cpf'|'cnpj'}.
    :param homologacao: troca o nome do comprador pelo texto que a SEFAZ exige
        em ambiente de teste.
    """
    regime = emitente.get('regime_tributario') or nfe_payload.CRT_NORMAL
    itens = ratear_desconto(itens, desconto_global)
    linhas = [nfe_payload.build_item(i, item, regime)
              for i, item in enumerate(itens, start=1)]

    total = sum((_dec(linha.get('valor_bruto')) - _dec(linha.get('valor_desconto'))
                 for linha in linhas), Decimal(0))

    payload = {
        'cnpj_emitente': only_digits(emitente.get('cnpj')),
        'data_emissao': nota.get('data_emissao'),
        'natureza_operacao': texto(
            nota.get('natureza_operacao') or NATUREZA_PADRAO, 60),
        'presenca_comprador': PRESENCA_PRESENCIAL,
        'local_destino': DESTINO_INTERNA,
        'modalidade_frete': FRETE_SEM,
        'items': linhas,
        'formas_pagamento': formas_de_pagamento(pagamentos, total),
    }

    adicionais = texto(nota.get('informacoes_adicionais'), 2000)
    if adicionais:
        payload['informacoes_adicionais_contribuinte'] = adicionais

    # O comprador só vai quando se identificou. CPF e CNPJ são exclusivos, e
    # documento torto não vai: melhor um cupom sem nome do que uma rejeição
    # com a fila do balcão esperando.
    if destinatario:
        documento = only_digits(destinatario.get('cnpj') or destinatario.get('cpf'))
        if documento and len(documento) in (11, 14):
            campo = 'cnpj_destinatario' if len(documento) == 14 else 'cpf_destinatario'
            payload[campo] = documento
            nome = (nfe_payload.NOME_DESTINATARIO_HOMOLOGACAO if homologacao
                    else texto(destinatario.get('nome'), 60))
            if nome:
                payload['nome_destinatario'] = nome
            # Consumidor no balcão não é contribuinte de ICMS.
            payload['indicador_inscricao_estadual_destinatario'] = (
                nfe_payload.IE_NAO_CONTRIBUINTE)

    return payload


def total_da_nota(payload):
    """A soma que a SEFAZ confere: bruto menos desconto, item a item."""
    return sum((_dec(i.get('valor_bruto')) - _dec(i.get('valor_desconto'))
                for i in payload.get('items') or []), Decimal(0))


def missing_fields(payload):
    """O que falta antes de gastar a viagem. Lista vazia = passa."""
    faltando = [c for c in CAMPOS_OBRIGATORIOS
                if payload.get(c) in (None, '', [])]
    for item in payload.get('items') or []:
        numero = item.get('numero_item', '?')
        for campo in CAMPOS_OBRIGATORIOS_ITEM:
            if item.get(campo) in (None, ''):
                faltando.append('items[%s].%s' % (numero, campo))
    pago = sum((_dec(f.get('valor_pagamento'))
                for f in payload.get('formas_pagamento') or []), Decimal(0))
    if payload.get('items') and pago < total_da_nota(payload):
        faltando.append('formas_pagamento (soma %s menor que a nota %s)' % (
            money(pago), money(total_da_nota(payload))))
    return faltando
