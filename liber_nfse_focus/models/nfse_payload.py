# -*- coding: utf-8 -*-
"""A regra da NFS-e municipal, sem Odoo.

Recebe dicionários já resolvidos (prestador, tomador, serviço) e devolve o JSON
que a Focus espera em `POST /v2/nfse`. Fica fora do ORM pelo mesmo motivo do
`nfe_payload` do liber_nfe_focus: o que mais quebra é conta e campo faltando, e
isso se testa sem banco.

Nomes de campo da documentação da Focus (NFSeRequest), lidos em 13/11/2026.
São Paulo é provedor próprio ("SaoPaulo"), endpoint municipal `/v2/nfse`, com
homologação e cancelamento pela API; `item_lista_servico` é obrigatório lá e
o código é o da tabela da prefeitura (3158 = redação, edição, revisão...).

O que NÃO vai na nota, de propósito:
  - `valor_iss`: quem calcula o ISS é a prefeitura, pela alíquota do código.
  - chave de acesso: NFS-e não tem. Ela é identificada por número + código de
    verificação, e nunca toca o `nfe_key` do liber_nfe_xml.
"""
import re
from decimal import Decimal, ROUND_HALF_UP

CENTAVO = Decimal('0.01')

# Municípios em que o serviço tributado no próprio município NÃO leva o
# município da prestação. São Paulo recusa com [1223] "Para serviço tributado em
# São Paulo ou exportação de serviços não informe o município onde o serviço
# foi prestado" (homologação, 13/11/2026); o exemplo do guia de SP também não
# traz o campo.
SEM_MUNICIPIO_DA_PRESTACAO = {'3550308'}

# Natureza da operação da NFS-e (não é a da NF-e): 1 = tributação no município.
NATUREZA_TRIBUTACAO_NO_MUNICIPIO = '1'

RETENCOES = ('valor_pis', 'valor_cofins', 'valor_inss', 'valor_ir', 'valor_csll')

# Reforma tributária (IBS/CBS). Em São Paulo a prefeitura recebe a versão 2 do
# layout, e o guia da Focus para SP marca estes como obrigatórios (lido em
# 13/11/2026, depois da rejeição [1002] "Versão do Schema XML Incorreto" de uma
# nota enviada sem eles). Os códigos são de tabela nacional:
#   ibs_cbs_classificacao_tributaria  cClassTrib, 6 dígitos (000001 = tributação integral)
#   codigo_nbs                        NBS, 9 dígitos (Nomenclatura Brasileira de Serviços)
#   codigo_indicador_operacao         cIndOp, 6 dígitos (onde o serviço é consumido)
CODIGOS_REFORMA = (
    ('ibs_cbs_classificacao_tributaria', 6, 'Classificação tributária IBS/CBS (cClassTrib)'),
    ('codigo_nbs', 9, 'Código NBS do serviço'),
    ('codigo_indicador_operacao', 6, 'Código indicador da operação (cIndOp)'),
)


def so_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def dinheiro(valor):
    """Decimal com dois dígitos, meio-para-cima (o round() do Python não é)."""
    return Decimal(str(valor or 0)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _documento(vat):
    """('cnpj'|'cpf', dígitos) pelo tamanho; (None, dígitos) se não serve."""
    digitos = so_digitos(vat)
    if len(digitos) == 14:
        return 'cnpj', digitos
    if len(digitos) == 11:
        return 'cpf', digitos
    return None, digitos


def missing_fields(prestador, tomador, servico):
    """O que falta ANTES de gastar uma chamada. Lista de frases legíveis."""
    faltas = []
    if len(so_digitos(prestador.get('cnpj'))) != 14:
        faltas.append('CNPJ do prestador (empresa)')
    if not so_digitos(prestador.get('inscricao_municipal')):
        faltas.append('Inscrição municipal do prestador (empresa, aba NFS-e)')
    if len(so_digitos(prestador.get('codigo_municipio'))) != 7:
        faltas.append('Código IBGE do município do prestador (empresa, aba NFS-e)')

    tipo, _digitos = _documento(tomador.get('vat'))
    if not tipo:
        faltas.append('CPF ou CNPJ do tomador (cliente)')
    if not (tomador.get('razao_social') or '').strip():
        faltas.append('Nome do tomador (cliente)')

    if not so_digitos(servico.get('item_lista_servico')):
        faltas.append('Código do serviço da prefeitura (produto ou empresa, aba NFS-e)')
    for campo, tamanho, rotulo in CODIGOS_REFORMA:
        if len(so_digitos(servico.get(campo))) != tamanho:
            faltas.append('%s, %s dígitos (produto ou empresa, aba NFS-e)'
                          % (rotulo, tamanho))
    if not (servico.get('discriminacao') or '').strip():
        faltas.append('Discriminação do serviço')
    valor = dinheiro(servico.get('valor_servicos'))
    if valor <= 0:
        faltas.append('Valor do serviço maior que zero')
    retido = sum((dinheiro(servico.get(c)) for c in RETENCOES), Decimal('0'))
    if retido < 0 or any(dinheiro(servico.get(c)) < 0 for c in RETENCOES):
        faltas.append('Retenções não podem ser negativas')
    elif valor > 0 and retido >= valor:
        faltas.append('Retenções somam o valor do serviço inteiro ou mais')
    return faltas


def _endereco_tomador(endereco):
    if not endereco:
        return None
    bloco = {
        'logradouro': (endereco.get('logradouro') or '').strip()[:125],
        'numero': (endereco.get('numero') or '').strip()[:10] or 'S/N',
        'complemento': (endereco.get('complemento') or '').strip()[:60] or None,
        'bairro': (endereco.get('bairro') or '').strip()[:60],
        'codigo_municipio': so_digitos(endereco.get('codigo_municipio')) or None,
        'uf': (endereco.get('uf') or '').strip().upper()[:2] or None,
        'cep': so_digitos(endereco.get('cep')) or None,
    }
    if not bloco['logradouro']:
        # Endereço sem rua não ajuda a prefeitura e pode derrubar a nota; sem
        # ele, SP aceita o tomador só com documento e nome.
        return None
    return {k: v for k, v in bloco.items() if v not in (None, '')}


def build_payload(prestador, tomador, servico, data_emissao,
                  optante_simples_nacional=False,
                  regime_especial_tributacao=None,
                  natureza_operacao=NATUREZA_TRIBUTACAO_NO_MUNICIPIO):
    """O JSON de `POST /v2/nfse`.

    :param data_emissao: string ISO 8601 com fuso ("2026-11-13T10:00:00-03:00").
    """
    tipo, digitos = _documento(tomador.get('vat'))
    bloco_tomador = {
        'razao_social': (tomador.get('razao_social') or '').strip()[:115],
    }
    if tipo:
        bloco_tomador[tipo] = digitos
    email = (tomador.get('email') or '').strip()
    if email:
        bloco_tomador['email'] = email[:80]
    telefone = so_digitos(tomador.get('telefone'))
    if 10 <= len(telefone) <= 11:
        bloco_tomador['telefone'] = telefone
    inscricao = so_digitos(tomador.get('inscricao_municipal'))
    if inscricao:
        bloco_tomador['inscricao_municipal'] = inscricao
    endereco = _endereco_tomador(tomador.get('endereco'))
    if endereco:
        bloco_tomador['endereco'] = endereco

    bloco_servico = {
        'valor_servicos': float(dinheiro(servico.get('valor_servicos'))),
        'iss_retido': bool(servico.get('iss_retido')),
        'item_lista_servico': so_digitos(servico.get('item_lista_servico')),
        'discriminacao': (servico.get('discriminacao') or '').strip()[:2000],
    }
    municipio = so_digitos(prestador.get('codigo_municipio'))
    if municipio not in SEM_MUNICIPIO_DA_PRESTACAO:
        bloco_servico['codigo_municipio'] = municipio
    if servico.get('aliquota'):
        bloco_servico['aliquota'] = float(Decimal(str(servico['aliquota'])))
    if servico.get('codigo_cnae'):
        bloco_servico['codigo_cnae'] = so_digitos(servico['codigo_cnae'])
    for campo in RETENCOES:
        valor = dinheiro(servico.get(campo))
        if valor:
            bloco_servico[campo] = float(valor)
    # Reforma: os três códigos, o valor final (sem desconto na fatura de
    # serviço, é o próprio valor dos serviços) e o IPI, que serviço não tem.
    for campo, _tamanho, _rotulo in CODIGOS_REFORMA:
        bloco_servico[campo] = so_digitos(servico.get(campo))
    bloco_servico['valor_final_cobrado'] = bloco_servico['valor_servicos']
    bloco_servico['valor_ipi'] = 0

    payload = {
        'data_emissao': data_emissao,
        'natureza_operacao': natureza_operacao,
        'optante_simples_nacional': bool(optante_simples_nacional),
        'prestador': {
            'cnpj': so_digitos(prestador.get('cnpj')),
            'inscricao_municipal': so_digitos(prestador.get('inscricao_municipal')),
            'codigo_municipio': so_digitos(prestador.get('codigo_municipio')),
        },
        'tomador': bloco_tomador,
        'servico': bloco_servico,
        # Reforma, nível raiz. Nota regular (não complementar), sem
        # exigibilidade suspensa, destinatário é o próprio tomador. Consumidor
        # final é a pessoa física; empresa contrata para a atividade dela.
        'consumidor_final': 1 if tipo == 'cpf' else 0,
        'exigibilidade_suspensa': 0,
        'finalidade_emissao': 0,
        'indicador_destinatario': 0,
    }
    if regime_especial_tributacao:
        payload['regime_especial_tributacao'] = str(regime_especial_tributacao)
    return payload


def valor_liquido(servico):
    """Valor do serviço menos as retenções federais (e o ISS, se retido)."""
    liquido = dinheiro(servico.get('valor_servicos'))
    for campo in RETENCOES:
        liquido -= dinheiro(servico.get(campo))
    if servico.get('iss_retido') and servico.get('aliquota'):
        liquido -= dinheiro(dinheiro(servico.get('valor_servicos'))
                            * Decimal(str(servico['aliquota'])) / 100)
    return liquido


def mensagem_de_erros(resposta):
    """Os `erros[]` da consulta numa frase: "[E1] mensagem (correção) | ..."."""
    partes = []
    for erro in (resposta or {}).get('erros') or []:
        if isinstance(erro, dict):
            texto = erro.get('mensagem') or ''
            if erro.get('codigo'):
                texto = '[%s] %s' % (erro['codigo'], texto)
            if erro.get('correcao'):
                texto = '%s (%s)' % (texto, erro['correcao'])
            partes.append(texto.strip())
        elif erro:
            partes.append(str(erro))
    if not partes and (resposta or {}).get('mensagem'):
        partes.append(resposta['mensagem'])
    return ' | '.join(p for p in partes if p)
