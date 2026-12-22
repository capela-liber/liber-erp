# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class OlistAccount(models.Model):
    _inherit = 'olist.account'

    # Os prazos moram na CONTA, não numa tela de configuração da casa: cada
    # empresa tem a sua conta Olist e o seu ritmo (uma emite nota no
    # dia, outra emite em lote). Os números iniciais são só o ponto de
    # partida.
    monitor_prazo_nota = fields.Integer(
        "Pago sem nota (dias)", default=1,
        help="Pedido pago que continua sem nota por mais dias do que isto "
             "aparece como fora do prazo. Dias de calendário, contados da "
             "data do pedido.")
    monitor_prazo_pacote = fields.Integer(
        "Com nota, sem baixa (dias úteis)", default=1,
        help="Pedido com nota cuja entrega da casa não foi validada por mais "
             "dias úteis do que isto aparece como fora do prazo. Conta da "
             "data de faturamento; sábado e domingo não contam.")
    monitor_prazo_entrega = fields.Integer(
        'Saiu sem "Entregue" (dias)', default=10,
        help="Pacote validado na casa que o Olist não marca como Entregue "
             "por mais dias do que isto ganha a marca de fora do prazo. Não "
             "muda a gravidade (o pedido segue como fechado, sem "
             "confirmação): serve para o filtro de quem procura extravio.")
    monitor_valor_especial = fields.Float(
        "Pedido especial a partir de (R$)", default=600.0,
        help="Pedido com valor igual ou maior que este é marcado como "
             "especial e vem primeiro no acompanhamento. Zero desliga.")
    monitor_especial_com_frete = fields.Boolean(
        "Contar o frete no valor do especial", default=True,
        help="Ligado: compara o total do pedido, frete incluído. Desligado: "
             "desconta o frete antes de comparar.")

    monitor_prazo_backorder = fields.Integer(
        "Backorder: Alerta após (dias)", default=10,
        help="Pedido despachado com falta (backorder aberta) vira Alerta "
             "quando a backorder passa deste número de dias. Conta do "
             "despacho da primeira parte, não da compra: o cliente já "
             "recebeu algo.")
    monitor_critico_backorder = fields.Integer(
        "Backorder: Crítico após (dias)", default=20,
        help="A backorder aberta há este número de dias vira Crítico. "
             "Zero: nunca vira Crítico, fica em Alerta.")
    monitor_critico_espera = fields.Integer(
        "Crítico: pago sem sair há (dias)", default=7,
        help="Pedido pago cujo pacote ainda não saiu da casa vira Crítico "
             "quando a espera do cliente, contada da compra, chega a este "
             "número de dias — com ou sem nota.")

    monitor_reler_dias = fields.Integer(
        "Reler a entrega por (dias)", default=60,
        help="Por quantos dias, contados da compra, o Odoo volta ao Olist "
             "para buscar a data de envio e de entrega de um pedido que já "
             "saiu. Cada releitura gasta uma chamada da cota; o mesmo pedido "
             "é relido no máximo a cada 3 dias. Zero desliga.")

    @api.constrains('monitor_prazo_nota', 'monitor_prazo_pacote',
                    'monitor_prazo_entrega', 'monitor_valor_especial',
                    'monitor_critico_espera', 'monitor_reler_dias')
    def _check_monitor_prazos(self):
        for conta in self:
            if min(conta.monitor_prazo_nota, conta.monitor_prazo_pacote,
                   conta.monitor_prazo_entrega,
                   conta.monitor_critico_espera,
                   conta.monitor_reler_dias) < 0:
                raise ValidationError(_(
                    "Os prazos do acompanhamento não podem ser negativos."))
            if conta.monitor_valor_especial < 0:
                raise ValidationError(_(
                    "O valor do pedido especial não pode ser negativo."))
