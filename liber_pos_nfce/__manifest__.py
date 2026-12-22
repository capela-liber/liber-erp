# -*- coding: utf-8 -*-
{
    'name': "Liber — NFC-e no Ponto de Venda",
    'summary': "Cada venda paga no balcão sai com NFC-e (modelo 65) pela Focus NFe",
    'description': """
O cupom fiscal do balcão.

A venda paga no Ponto de Venda vira NFC-e na hora, pela Focus NFe -- a mesma
conta e o mesmo token da NF-e 55 do ``liber_nfe_focus``. A NFC-e é síncrona:
a SEFAZ responde na mesma requisição, e o pedido guarda número, chave, QR
Code, protocolo e o XML anexo.

O que a NFC-e exige, e que não é código:

  - o **CSC** (Código de Segurança do Contribuinte) da empresa, gerado na
    SEFAZ e cadastrado na Focus. Sem ele a Focus recusa com "Código CSC não
    configurado". Em SP o CSC é por CNPJ base; o de homologação é outro;
  - a NFC-e habilitada no cadastro da empresa na Focus, com a série 65.

O que o módulo decide:

  - **a venda nunca se perde por causa da nota.** Falha da Focus, da rede ou
    do cadastro vira status no pedido, e um agendamento reenvia a cada dez
    minutos com a mesma referência -- se a Focus chegou a autorizar, volta o
    mesmo cupom, não um segundo;
  - pedido marcado para fatura sai com NF-e 55, e não com cupom;
  - o desconto global do PDV (linha negativa) é rateado nos itens, porque a
    NFC-e não aceita item negativo;
  - o troco sai do dinheiro: o cupom declara o que ficou no caixa;
  - o cartão sai como "não integrado" (a maquininha entra digitada);
  - cancelamento só até 30 minutos depois da emissão, como manda a SEFAZ.

Ligar é por caixa, nas Definições do Ponto de Venda: "Emite NFC-e" e a
operação (102 na loja, 104 fora do estabelecimento). A forma de pagamento
na SEFAZ se ajusta em cada meio de pagamento.

Rodar os testes::

    odoo -d testing -u liber_pos_nfce --test-enable \\
         --test-tags '/liber_pos_nfce' --stop-after-init
""",
    'author': 'EdLab Press',
    'category': 'Sales/Point of Sale',
    'version': '19.0.1.2.0',
    'license': 'AGPL-3',
    'depends': ['point_of_sale', 'liber_nfe_focus'],
    'external_dependencies': {'python': ['requests', 'pytz']},
    'data': [
        'security/ir.model.access.csv',
        'data/nfce_cron.xml',
        'views/pos_order_views.xml',
        'views/pos_config_views.xml',
        'wizard/nfce_cancel_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'liber_pos_nfce/static/src/js/nfce_tour.js',
        ],
        # O recibo do balcão vira DANFE NFC-e: chave, QR Code da SEFAZ e
        # protocolo, e o rodapé "Desenvolvido por Liber".
        'point_of_sale._assets_pos': [
            'liber_pos_nfce/static/src/js/order_receipt_nfce.js',
            'liber_pos_nfce/static/src/xml/order_receipt_nfce.xml',
        ],
        'web.assets_tests': [
            'liber_pos_nfce/static/tests/tours/recibo_nfce_tour.js',
        ],
    },
    'installable': True,
    'application': False,
}
