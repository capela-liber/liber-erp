# -*- coding: utf-8 -*-
"""What the SAC sees when part of an Olist order went to dropship.

The customer gets two packages: the depot's, with the Olist tracking, and
the printer's, from another sender and with a tracking code Olist never
hears of. Everything here is read with superuser rights -- whoever answers
the SAC need not have rights on sales or purchases to know where the
second package stands.
"""
from odoo import api, fields, models


class OlistOrder(models.Model):
    _inherit = 'olist.order'

    tem_dropship = fields.Boolean(
        "Tem dropship", compute='_compute_tem_dropship', store=True,
        index=True,
        help="Parte deste pedido segue em dropship (Meta Brasil), em outro "
             "pacote e com outro rastreio.")
    dropship_resumo = fields.Text(
        "Dropship", compute='_compute_dropship', compute_sudo=True,
        help="Cada SO anexa: o que vai pela gráfica e onde está.")
    dropship_rastreio_codigo = fields.Char(
        "Código de rastreio do dropship", compute='_compute_dropship',
        compute_sudo=True,
        help="O código que a Meta informa para a segunda remessa. O primeiro "
             "pacote segue com o código do Olist.")
    dropship_rastreio_url = fields.Char(
        "Link de rastreio do dropship", compute='_compute_dropship',
        compute_sudo=True)
    dropship_prazo_dias = fields.Integer(
        "Prazo da gráfica (dias)", compute='_compute_dropship', compute_sudo=True)
    dropship_frete_absorvido = fields.Float(
        "Frete absorvido", compute='_compute_dropship', compute_sudo=True,
        help="O que a Meta cobra para levar a segunda remessa: custo nosso, "
             "o cliente não paga.")

    @api.depends('sale_order_id.shortage_child_ids')
    def _compute_tem_dropship(self):
        for pedido in self:
            pedido.tem_dropship = bool(pedido.sudo().sale_order_id.shortage_child_ids)

    def _dropship_anexas(self):
        self.ensure_one()
        return self.sudo().sale_order_id.shortage_child_ids

    @staticmethod
    def _rotulo(record, campo):
        valor = record[campo]
        return dict(record._fields[campo]._description_selection(
            record.env)).get(valor, valor) if valor else ''

    def _compute_dropship(self):
        for pedido in self:
            linhas, codigo, rastreio, prazo, frete = [], False, False, 0, 0.0
            for so in pedido._dropship_anexas().with_context(lang=self.env.lang):
                itens = ", ".join(
                    "%g × %s" % (l.product_uom_qty, l.product_id.name)
                    for l in so.order_line
                    if not l.is_delivery and not l.display_type)
                if so.state == 'cancel':
                    linhas.append(self.env._(
                        "%(so)s cancelada: %(itens)s não serão enviados.",
                        so=so.name, itens=itens))
                    continue
                if so.state in ('draft', 'sent'):
                    onde = self.env._("aguarda o comercial confirmar")
                else:
                    compra = so.metabrasil_purchase_order_ids[:1]
                    onde = self.env._("na gráfica: %s",
                                      self._rotulo(compra, 'metabrasil_status')
                                      or self.env._("a enviar"))
                linhas.append("%s · %s — %s" % (so.name, itens, onde))
                saidas = so.picking_ids.filtered(lambda p: p.state != 'cancel')
                # the Meta status cron writes both on the dropship picking,
                # which the attached order shares with the print order
                codigo = codigo or next(
                    (p.carrier_tracking_ref for p in saidas
                     if p.carrier_tracking_ref), False)
                rastreio = rastreio or next(
                    (p.metabrasil_tracking_url for p in saidas
                     if p.metabrasil_tracking_url), False)
                prazo = max(prazo, so.metabrasil_delivery_days or 0)
                frete += so.shortage_freight_absorbed
            pedido.dropship_resumo = "\n".join(linhas)
            pedido.dropship_rastreio_codigo = codigo
            pedido.dropship_rastreio_url = rastreio
            pedido.dropship_prazo_dias = prazo
            pedido.dropship_frete_absorvido = frete

    def _compute_sac_itens_pendentes(self):
        """A backorder sent to dropship is cancelled: without this, the
        pending items would vanish as if nothing were missing."""
        super()._compute_sac_itens_pendentes()
        for pedido in self.filtered('tem_dropship'):
            extras = []
            for so in pedido._dropship_anexas().filtered(
                    lambda s: s.state != 'cancel'):
                for linha in so.order_line:
                    if linha.is_delivery or linha.display_type:
                        continue
                    falta = linha.product_uom_qty - linha.qty_delivered
                    if falta > 0:
                        extras.append(self.env._(
                            "%(qty)s × %(titulo)s (direto da gráfica)",
                            qty="%g" % falta, titulo=linha.product_id.name))
            if extras:
                pedido.sac_itens_pendentes = "\n".join(
                    filter(None, [pedido.sac_itens_pendentes] + extras))


class OlistOrderLine(models.Model):
    """Na aba Itens, o livro que segue em dropship: o caminhão, ao lado do
    ícone do depósito. Sem ele, o livro mandado à Meta some da backorder e
    parece que nada falta."""
    _inherit = 'olist.order.line'

    dropship_falta_enviar = fields.Float(
        "Segue em dropship", compute='_compute_dropship_falta_enviar',
        compute_sudo=True, digits='Product Unit of Measure',
        help="Quanto deste item segue em dropship pela Meta Brasil e ainda "
             "não foi entregue.")

    def _compute_dropship_falta_enviar(self):
        for pedido in self.order_id:
            falta = {}
            for so in pedido._dropship_anexas().filtered(
                    lambda s: s.state != 'cancel'):
                for linha in so.order_line:
                    if linha.is_delivery or linha.display_type:
                        continue
                    resto = linha.product_uom_qty - linha.qty_delivered
                    if resto > 0:
                        falta[linha.product_id] = falta.get(
                            linha.product_id, 0.0) + resto
            for linha in self.filtered(lambda l: l.order_id == pedido):
                resto = falta.get(linha.product_id, 0.0)
                linha.dropship_falta_enviar = min(linha.quantidade or 0.0, resto)
                if linha.product_id:
                    falta[linha.product_id] = resto - linha.dropship_falta_enviar
        (self - self.filtered('order_id')).dropship_falta_enviar = 0.0

    def action_dropship_resumo(self):
        """O caminhão responde onde está a segunda remessa, sem abrir a
        venda (quem atende o SAC nem sempre tem direito a vendas)."""
        self.ensure_one()
        pedido = self.order_id
        texto = pedido.dropship_resumo or ''
        if pedido.dropship_rastreio_codigo:
            texto += "\n" + self.env._("Rastreio: %s",
                                        pedido.dropship_rastreio_codigo)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': self.env._("Segue em dropship (Meta Brasil)"),
                       'message': texto, 'sticky': False, 'type': 'info'},
        }
