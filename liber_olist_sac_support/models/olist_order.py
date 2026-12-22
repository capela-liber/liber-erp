# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import email_normalize

from odoo.addons.liber_olist_sac.models import sac_rules

# Quem comprou há mais tempo que isto, e não tem pedido em andamento, já não
# é "comprador" para o roteamento: o e-mail vira chamado, como sempre.
DIAS_COMPRADOR = 180


class OlistOrder(models.Model):
    _inherit = 'olist.order'

    @api.model
    def _sac_e_endereco_da_casa(self, email):
        """Usuário interno ou domínio de e-mail de uma das empresas. Há
        compras de teste com o e-mail da casa (marketing@, jorge@): sem esta
        guarda, o e-mail da própria equipe iria parar num pedido."""
        if self.env['res.users'].sudo().with_context(active_test=False).search_count(
                [('email_normalized', '=', email), ('share', '=', False)]):
            return True
        dominio = email.rpartition('@')[2]
        return bool(self.env['mail.alias.domain'].sudo().search_count(
            [('name', '=ilike', dominio)]))

    @api.model
    def _sac_pedido_do_comprador(self, email_from, assunto=''):
        """O pedido do Olist de quem escreveu, ou um recordset vazio.

        Só pelo e-mail do comprador: o número no assunto, sozinho, não basta
        para tirar um e-mail do Atendimento (o comercial@ recebe números de
        livraria, de nota, de outra loja). Ele só desempata entre os pedidos
        do mesmo comprador.
        """
        email = email_normalize(email_from or '')
        if not email or self._sac_e_endereco_da_casa(email):
            return self.browse()
        corte = fields.Datetime.now() - timedelta(days=DIAS_COMPRADOR)
        pedidos = self.sudo().search([
            ('cliente_email', '=ilike', email),
            '|', ('monitor_em_andamento', '=', True),
                 ('data_pedido', '>=', corte)])
        if not pedidos:
            return self.browse()
        for numero in sac_rules.numeros_citados(assunto or '', ''):
            citados = pedidos.filtered(
                lambda p: numero in (p.numero, p.numero_ecommerce))
            if len(citados) == 1:
                return self.browse(citados.id)
        escolhido = sac_rules.escolhe_pedido([
            (p.id, p.monitor_em_andamento, p.data_pedido) for p in pedidos])
        return self.browse(escolhido) if escolhido else self.browse()
