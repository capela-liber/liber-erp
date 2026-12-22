# -*- coding: utf-8 -*-
{
    'name': "NFS-e — Emissão pela Focus NFe",
    'summary': "Emite a nota fiscal de serviço (NFS-e municipal) pela Focus, a partir da fatura",
    'description': """
Emissão de NFS-e municipal pela Focus NFe, a partir da fatura de serviço.

Nasceu em 13/11/2026 para a Logopoiese, que fatura serviço editorial em São
Paulo e emitia a nota fora do Odoo. É o par do liber_nfe_focus: mesma empresa
na Focus, mesmo token, mesmo ambiente (homologação/produção) e mesmo
certificado A1 -- quem assina e transmite à prefeitura é o servidor da Focus.

São Paulo (IBGE 3550308), conferido na API da Focus em 13/11/2026: provedor
próprio "SaoPaulo", endpoint municipal ``/v2/nfse``, com homologação e
cancelamento pela API; exige certificado e o código do serviço
(``item_lista_servico``, da tabela da prefeitura: 3158 = redação, edição,
revisão). O ISS quem calcula é a prefeitura.

Como se usa
-----------

- Empresa > aba NFS-e: inscrição municipal, município IBGE, código do serviço e
  alíquota padrão. Na Focus, a NFS-e precisa estar habilitada no cadastro.
- Produto de serviço: o código e a alíquota dele, se diferentes do padrão.
- Fatura em que TODAS as linhas são serviço: o botão é "Emitir NFS-e" (o de
  NF-e some). Retenções na fonte (ISS retido, IR, CSLL, PIS, COFINS, INSS) se
  informam na aba NFS-e e vão para a nota.
- A emissão é assíncrona: a nota sai "Processando" e a autorização chega no
  botão Consultar ou no cron de dez em dez minutos. Autorizada, PDF e XML
  ficam anexados à fatura.

O que este módulo NÃO toca: o liber_nfe_xml
-------------------------------------------

O liber_nfe_xml amarra fatura, XML e painel pela chave de acesso de 44 dígitos
da NF-e (``nfe_key``). NFS-e não tem chave de acesso. Então a NFS-e vive só em
campos ``nfse_*``: não preenche ``nfe_key``, não entrega XML ao painel, e o XML
fica anexado à fatura com o nome ``NFSe-<número>.xml`` -- o cron do painel não
varre anexo de fatura, e o filtro dele procura ``nfe.xml`` no nome. Há teste
para isso.

As retenções vão para a nota e mostram o líquido; a contabilização delas
continua como hoje (na baixa do recebimento).

Testes
------

- ``tests/test_nfse_payload.py`` -- a regra pura: payload, CPF x CNPJ,
  retenções, líquido, o que falta antes de gastar uma chamada.
- ``tests/test_focus_nfse_client.py`` -- o HTTP com sessão falsa.
- ``tests/test_account_move_nfse.py`` -- fatura -> nota no banco, com a Focus
  falsa: autorização, rejeição e nova ref, cancelamento, documentos anexados e
  a separação do liber_nfe_xml.
- ``tests/test_tour_nfse.py`` -- o tour do assistente financeiro emitindo.

Rodar::

    odoo -d <banco> -u liber_nfse_focus --test-enable \\
         --test-tags '/liber_nfse_focus' --stop-after-init
    """,
    'author': "EdLab Press",
    'category': 'Accounting',
    'version': '19.0.1.2.1',
    'license': 'AGPL-3',
    'depends': ['liber_nfe_focus'],
    'external_dependencies': {'python': ['requests', 'pytz']},
    'data': [
        'security/ir.model.access.csv',
        'data/nfse_cron.xml',
        'views/res_company_views.xml',
        'views/res_partner_views.xml',
        'views/product_views.xml',
        'views/account_move_views.xml',
        'wizard/nfse_cancel_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_nfse_focus/static/src/js/nfse_emitir_tour.js',
        ],
    },
    'installable': True,
    'application': False,
}
