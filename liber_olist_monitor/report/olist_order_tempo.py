# -*- coding: utf-8 -*-
"""Em quanto tempo a casa emite a nota, expede e entrega — por lugar.

Pergunta do dono (12/12/2026): "qual a nossa média de atendimento por capitais
e cidade? em quanto tempo estamos expedindo e emitindo nota?". A resposta saiu
de uma consulta avulsa; esta visão a deixa na tela.

É uma VISÃO do banco, não campo guardado no pedido, por um motivo de conta: o
pedido sem nota tem de ficar FORA da média da nota. Campo numérico guardado
grava zero onde não há valor, e o zero entraria na média como "nota no mesmo
dia". Na visão o vazio é NULL e a média o ignora.

Três relógios, todos em dias de calendário desde a data do pedido:
- nota: data de faturamento no Olist;
- saída: a primeira entrega da venda VALIDADA no Odoo (fuso de São Paulo);
- entrega: data de entrega informada pelo Olist.

Duas ressalvas que a tela não deixa esquecer (estão na ajuda dos campos):
- entregas validadas em lote na carga do Odoo dão saída antes do pedido ou
  meses depois; a saída negativa fica vazia, e o filtro padrão olha só os
  últimos 90 dias;
- o Olist nem sempre confirma a entrega: a coluna dela pode cobrir poucos
  pedidos recentes.
"""
from odoo import fields, models, tools

# Capitais sem acento e em minúsculas, como a visão compara.
CAPITAIS = (
    'sao paulo', 'rio de janeiro', 'belo horizonte', 'salvador', 'fortaleza',
    'recife', 'porto alegre', 'curitiba', 'brasilia', 'manaus', 'belem',
    'goiania', 'florianopolis', 'vitoria', 'natal', 'joao pessoa', 'maceio',
    'aracaju', 'teresina', 'sao luis', 'campo grande', 'cuiaba', 'palmas',
    'porto velho', 'rio branco', 'boa vista', 'macapa',
)
_SEM_ACENTO = ("translate(lower(trim(coalesce(o.entrega_cidade, ''))), "
               "'áàãâäéèêëíìîïóòõôöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')")


class OlistOrderTempo(models.Model):
    _name = 'olist.order.tempo'
    _description = "Olist: tempos de atendimento"
    _auto = False
    _rec_name = 'order_id'
    _order = 'data_pedido desc, id desc'

    order_id = fields.Many2one('olist.order', "Pedido", readonly=True)
    account_id = fields.Many2one('olist.account', "Conta", readonly=True)
    company_id = fields.Many2one('res.company', "Empresa", readonly=True)
    canal = fields.Char("Canal", readonly=True)
    data_pedido = fields.Date("Data do pedido", readonly=True)
    cidade = fields.Char("Cidade", readonly=True)
    uf = fields.Char("UF", readonly=True)
    tipo_cidade = fields.Selection(
        [('capital', "Capital"), ('interior', "Interior")],
        string="Capital ou interior", readonly=True)
    valor = fields.Float("Valor", readonly=True)
    pedidos = fields.Integer(
        "Pedidos", readonly=True, aggregator='sum',
        help="Quantos pedidos pagos há no grupo: o tamanho da amostra por "
             "trás de cada média. Média de 3 pedidos não vale a de 300.")
    dias_nota = fields.Float(
        "Dias até a nota", readonly=True, aggregator='avg', digits=(16, 1),
        help="Do pedido à nota fiscal, em dias de calendário. Pedido sem "
             "nota fica fora da média.")
    dias_saida = fields.Float(
        "Dias até a saída", readonly=True, aggregator='avg', digits=(16, 1),
        help="Do pedido à primeira entrega validada no Odoo. Pedido sem "
             "entrega validada fica fora da média. Entregas validadas em "
             "lote na carga do Odoo (antes de outubro de 2026) distorcem os "
             "meses antigos.")
    dias_entrega = fields.Float(
        "Dias até a entrega", readonly=True, aggregator='avg',
        digits=(16, 1),
        help="Do pedido à entrega informada pelo Olist. O Olist nem "
             "sempre confirma a entrega: quando não confirma, o pedido fica "
             "fora desta média.")
    tem_nota = fields.Boolean("Tem nota", readonly=True)
    saiu = fields.Boolean("Saiu da casa", readonly=True)
    entregue = fields.Boolean("Entrega confirmada", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        capitais = ", ".join("'%s'" % c for c in CAPITAIS)
        # Só pedido pago e que é venda: o carrinho em aberto, o cancelado e a
        # bonificação não medem atendimento a quem comprou.
        self.env.cr.execute("""
            CREATE VIEW %(tabela)s AS
            SELECT o.id AS id,
                   o.id AS order_id,
                   o.account_id,
                   o.company_id,
                   o.canal,
                   o.data_pedido,
                   initcap(trim(o.entrega_cidade)) AS cidade,
                   o.entrega_uf AS uf,
                   CASE WHEN %(sem_acento)s IN (%(capitais)s)
                        THEN 'capital' ELSE 'interior' END AS tipo_cidade,
                   o.valor,
                   1 AS pedidos,
                   (o.data_faturamento - o.data_pedido)::float AS dias_nota,
                   CASE WHEN s.saida_em >= o.data_pedido
                        THEN (s.saida_em - o.data_pedido)::float END
                       AS dias_saida,
                   CASE WHEN o.data_entrega >= o.data_pedido
                        THEN (o.data_entrega - o.data_pedido)::float END
                       AS dias_entrega,
                   o.data_faturamento IS NOT NULL AS tem_nota,
                   coalesce(s.saida_em >= o.data_pedido, FALSE) AS saiu,
                   coalesce(o.data_entrega >= o.data_pedido, FALSE) AS entregue
              FROM olist_order o
              LEFT JOIN LATERAL (
                   SELECT (min(p.date_done) AT TIME ZONE 'UTC'
                           AT TIME ZONE 'America/Sao_Paulo')::date AS saida_em
                     FROM stock_picking p
                     JOIN stock_picking_type t ON t.id = p.picking_type_id
                    WHERE p.sale_id = o.sale_order_id
                      AND t.code = 'outgoing'
                      AND p.state = 'done') s ON TRUE
             WHERE o.active
               AND o.data_pedido IS NOT NULL
               AND coalesce(o.situacao, '') NOT IN ('Em aberto', 'Cancelado')
               AND NOT coalesce(o.e_bonificacao, FALSE)
        """ % {'tabela': self._table, 'sem_acento': _SEM_ACENTO,
               'capitais': capitais})
