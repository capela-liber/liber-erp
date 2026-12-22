# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.tools import email_normalize, html2plaintext

from . import sac_rules


class OlistOrder(models.Model):
    # As atividades (os "jobs" da casa) no pedido: ligar o cliente,
    # cobrar a gráfica, conferir a segunda remessa. Pedido do dono, 16/12/2026.
    _name = 'olist.order'
    _inherit = ['olist.order', 'mail.activity.mixin']

    # O e-mail do comprador, como o Olist o informa, é o destinatário natural
    # da resposta: com isto o "Enviar mensagem" do histórico e os modelos de
    # e-mail já o sugerem, mesmo sem contato no Odoo.
    _primary_email = 'cliente_email'

    sac_pendente = fields.Boolean(
        "Cliente aguarda resposta", readonly=True, copy=False, index=True,
        help="O cliente escreveu e ninguém da casa respondeu ainda. Liga "
             "quando chega e-mail do cliente; desliga com a primeira resposta "
             "enviada (\"Enviar mensagem\" — a nota interna não conta).")
    sac_entrada_em = fields.Datetime(
        "Última mensagem do cliente", readonly=True, copy=False)
    sac_respondido_em = fields.Datetime(
        "Última resposta do SAC", readonly=True, copy=False)

    # Os PARÂMETROS dos modelos de resposta moram no pedido, e não só no
    # assistente: a previsão dada ao cliente é compromisso da casa, e quem
    # abrir o pedido amanhã precisa ver o que foi prometido.
    sac_previsao_dias = fields.Integer(
        "Previsão prometida (dias úteis)", copy=False,
        help="Dias úteis prometidos ao cliente para a próxima remessa "
             "(1, 2...), contados do dia da resposta.")
    sac_previsao_data = fields.Date(
        "Próxima remessa prevista para", copy=False,
        help="A data que o cliente recebeu na última resposta por modelo.")
    # O que o MODELO mostra: a previsão gravada ou, se ninguém prometeu
    # nada ainda, o padrão da conta a partir de hoje. Sem isto, o modelo de
    # backorder escolhido direto no e-mail (o ⋮ do compositor, ou o campo
    # Modelo de resposta) saía com prazo zero e sem data.
    sac_previsao_efetiva_dias = fields.Integer(
        "Previsão usada nos modelos (dias úteis)",
        compute='_compute_sac_previsao_efetiva')
    # O prazo POR EXTENSO, para o e-mail: o cliente lê "de 2 dias úteis",
    # não um código da casa.
    sac_previsao_texto = fields.Char(
        "Prazo usado nos modelos", compute='_compute_sac_previsao_efetiva')
    sac_previsao_efetiva_data = fields.Date(
        "Data usada nos modelos", compute='_compute_sac_previsao_efetiva')
    # compute_sudo: quem atende o SAC nem sempre tem direito a vendas, e
    # este campo lê as saídas pela venda -- sem isto, abrir um pedido já
    # importado dava "Access Error" em Pedido de venda (achado pelo tour do
    # dropship, 17/12/2026: o tour do SAC usava pedido sem venda ligada).
    sac_itens_pendentes = fields.Text(
        "Itens que faltam enviar", compute='_compute_sac_itens_pendentes',
        compute_sudo=True,
        help="O que está nas saídas ainda não validadas deste pedido — numa "
             "backorder, o que fica para a segunda remessa.")

    @api.depends('sac_previsao_dias', 'sac_previsao_data',
                 'account_id.sac_previsao_dias')
    def _compute_sac_previsao_efetiva(self):
        hoje = fields.Date.context_today(self)
        for pedido in self:
            if pedido.sac_previsao_data:
                pedido.sac_previsao_efetiva_dias = pedido.sac_previsao_dias
                pedido.sac_previsao_efetiva_data = pedido.sac_previsao_data
            else:
                dias = pedido.account_id.sac_previsao_dias
                pedido.sac_previsao_efetiva_dias = dias
                pedido.sac_previsao_efetiva_data = sac_rules.soma_dias_uteis(
                    hoje, dias)
            pedido.sac_previsao_texto = sac_rules.prazo_por_extenso(
                pedido.sac_previsao_efetiva_dias)

    def _sac_grava_previsao_padrao(self):
        """Quem respondeu pelo compositor prometeu a previsão efetiva:
        ela passa a ser a do pedido, como se viesse do assistente."""
        for pedido in self.filtered(lambda p: not p.sac_previsao_data):
            pedido.sudo().write({
                'sac_previsao_dias': pedido.sac_previsao_efetiva_dias,
                'sac_previsao_data': pedido.sac_previsao_efetiva_data,
            })

    def _sac_quantidades_pendentes(self):
        """{produto: quantidade} do que ainda não saiu do depósito: as
        backorders abertas; sem backorder, as saídas abertas inteiras."""
        self.ensure_one()
        saidas = self.sale_order_id.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing'
            and p.state not in ('done', 'cancel'))
        backorders = saidas.filtered('backorder_id')
        falta = {}
        for move in (backorders or saidas).move_ids:
            if move.state != 'cancel':
                falta[move.product_id] = falta.get(
                    move.product_id, 0.0) + move.product_uom_qty
        return falta

    def _compute_sac_itens_pendentes(self):
        for pedido in self:
            saidas = pedido.sale_order_id.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing'
                and p.state not in ('done', 'cancel'))
            # Numa backorder, o que falta é só a backorder; sem backorder,
            # é a saída inteira que ainda não foi validada.
            backorders = saidas.filtered('backorder_id')
            linhas = []
            for move in (backorders or saidas).move_ids:
                if move.state == 'cancel':
                    continue
                linhas.append("%s × %s" % (
                    ('%g' % move.product_uom_qty),
                    move.product_id.name or move.description_picking or ''))
            pedido.sac_itens_pendentes = "\n".join(linhas)

    # ------------------------------------------------------------------
    # O e-mail que chega no SAC
    # ------------------------------------------------------------------

    @api.model
    def _sac_acha_pedido(self, msg_dict, account_id=False):
        """O pedido de que o e-mail fala, ou um recordset vazio.

        Duas provas, nesta ordem: o número do pedido citado (no Olist ou no
        marketplace) e, sem número, o e-mail do comprador. O número só vale
        se apontar UM pedido — dois pedidos com o mesmo número em contas
        diferentes não se resolvem no palpite.
        """
        dominio = [('account_id', '=', account_id)] if account_id else []
        corpo = html2plaintext(msg_dict.get('body') or '')
        for numero in sac_rules.numeros_citados(msg_dict.get('subject'),
                                                corpo):
            achados = self.search(dominio + [
                '|', ('numero', '=', numero),
                     ('numero_ecommerce', '=', numero)], limit=2)
            if len(achados) == 1:
                return achados
        email = email_normalize(msg_dict.get('email_from') or '')
        if email:
            achados = self.search(dominio + [('cliente_email', '=ilike', email)])
            escolhido = sac_rules.escolhe_pedido([
                (p.id, p.monitor_em_andamento, p.data_pedido)
                for p in achados])
            if escolhido:
                return self.browse(escolhido)
        return self.browse()

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        """O e-mail novo do SAC vai para o pedido que ele cita.

        O alias do SAC aponta para o pedido do Olist, mas o pedido não nasce
        de e-mail — é espelho do Olist. Então nada se cria aqui: achado o
        pedido, a mensagem entra no histórico dele; não achado, vira um
        "E-mail sem pedido", que alguém da casa vincula depois.
        """
        valores = dict(custom_values or {})
        conta = valores.get('account_id') or False
        pedido = self._sac_acha_pedido(msg_dict, conta)
        if pedido:
            responsavel = pedido.account_id.sac_responsavel_id.partner_id
            if responsavel:
                pedido.message_subscribe(partner_ids=responsavel.ids)
            return pedido
        avulso_vals = {'account_id': conta} if conta else {}
        return self.env['olist.sac.avulso'].message_new(
            msg_dict, avulso_vals)

    def message_post(self, **kwargs):
        """Resposta ao cliente sai como e-mail de gente, sem moldura."""
        if (kwargs.get('message_type', 'notification') == 'comment'
                and kwargs.get('subtype_xmlid', 'mail.mt_comment')
                == 'mail.mt_comment'
                # O compositor manda a chave mesmo vazia: vale a ausência
                # de layout, não a ausência da chave.
                and not kwargs.get('email_layout_xmlid')):
            kwargs['email_layout_xmlid'] = 'liber_olist_sac.mail_layout_sac'
        return super().message_post(**kwargs)

    def _message_post_after_hook(self, message, msg_values):
        res = super()._message_post_after_hook(message, msg_values)
        self._sac_marca(message)
        return res

    def _sac_recebe_conversa(self, origem):
        """Muda para este pedido a conversa de outro registro (o e-mail sem
        pedido, um chamado do Atendimento): mensagens e anexos. Se a última
        palavra foi do cliente, o pedido fica aguardando resposta."""
        self.ensure_one()
        mensagens = self.env['mail.message'].sudo().search([
            ('model', '=', origem._name), ('res_id', '=', origem.id),
            ('message_type', '!=', 'notification')])
        anexos = mensagens.attachment_ids
        mensagens.write({'model': self._name, 'res_id': self.id})
        anexos.write({'res_model': self._name, 'res_id': self.id})
        do_cliente = mensagens.filtered(
            lambda m: m.message_type == 'email'
            and not self._sac_e_da_casa(m.author_id))
        da_casa = mensagens.filtered(
            lambda m: m.message_type == 'comment'
            and self._sac_e_da_casa(m.author_id)
            and m.subtype_id == self.env.ref('mail.mt_comment'))
        if do_cliente:
            ultima = max(do_cliente.mapped('date'))
            respondida = da_casa and max(da_casa.mapped('date')) > ultima
            if not respondida:
                self.sudo().write({'sac_pendente': True,
                                   'sac_entrada_em': ultima})
        return mensagens

    @api.model
    def _sac_e_da_casa(self, autor):
        return bool(autor.sudo().user_ids.filtered(lambda u: not u.share))

    def _sac_marca(self, message):
        """Liga ou desliga o "cliente aguarda resposta" pela mensagem."""
        mt_comment = self.env.ref('mail.mt_comment', raise_if_not_found=False)
        da_casa = self._sac_e_da_casa(message.author_id)
        if message.message_type == 'email' and not da_casa:
            self.sudo().write({'sac_pendente': True,
                               'sac_entrada_em': message.date})
        elif (message.message_type == 'comment' and da_casa
              and mt_comment and message.subtype_id == mt_comment):
            self.sudo().write({'sac_pendente': False,
                               'sac_respondido_em': fields.Datetime.now()})

    # ------------------------------------------------------------------
    # Botões
    # ------------------------------------------------------------------

    def action_sac_responder(self):
        """Abre o assistente de resposta por modelo."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Responder com modelo"),
            'res_model': 'olist.sac.responder',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    def action_sac_respondido(self):
        """Tira o envelope sem mandar e-mail: a resposta foi por telefone,
        WhatsApp ou pelo próprio marketplace."""
        self.sudo().write({'sac_pendente': False,
                           'sac_respondido_em': fields.Datetime.now()})
        for pedido in self:
            pedido.message_post(
                body=_("Marcado como respondido fora do e-mail por %s.",
                       self.env.user.name),
                message_type='comment', subtype_xmlid='mail.mt_note')
        return True


class OlistOrderLine(models.Model):
    """Na aba Itens, o que ainda não saiu, no padrão do depósito: o ícone de
    gráfico vermelho, que abre a previsão do estoque do livro (pedido do
    dono, 16/12/2026, no lugar do campo de texto "Itens que faltam enviar").
    """
    _inherit = 'olist.order.line'

    # compute_sudo: como sac_itens_pendentes, lê as saídas pela venda, e
    # quem atende o SAC nem sempre tem direito a vendas.
    sac_falta_enviar = fields.Float(
        "Falta enviar", compute='_compute_sac_falta_enviar', compute_sudo=True,
        digits='Product Unit of Measure',
        help="Quanto deste item ainda não saiu do depósito (numa backorder, o "
             "que ficou para a segunda remessa).")

    @api.depends('order_id', 'product_id', 'quantidade')
    def _compute_sac_falta_enviar(self):
        for pedido in self.order_id:
            falta = pedido._sac_quantidades_pendentes()
            for linha in self.filtered(lambda l: l.order_id == pedido):
                resto = falta.get(linha.product_id, 0.0)
                linha.sac_falta_enviar = min(linha.quantidade or 0.0, resto)
                if linha.product_id:
                    falta[linha.product_id] = resto - linha.sac_falta_enviar
        (self - self.filtered('order_id')).sac_falta_enviar = 0.0

    def action_sac_previsao_estoque(self):
        """A previsão do estoque do livro, como no ícone do depósito."""
        self.ensure_one()
        acao = self.product_id.action_product_forecast_report()
        acao['context'] = {'active_model': 'product.product',
                           'active_id': self.product_id.id}
        return acao
