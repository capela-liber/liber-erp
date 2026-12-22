# -*- coding: utf-8 -*-
"""Abrir e fechar os caixas da feira.

O caixa não nasce com a feira. Nem toda feira vende no balcão -- há a que só
expõe, e há a que vende pela maquininha de outra pessoa --, e criar um Ponto
de Venda para cada evento encheria a tela de quem opera o PDV da casa com
caixas que ninguém abriu. Aqui se declara QUANTOS caixas a feira tem, e o
botão abre essa quantidade.

Caixa é plural porque feira grande é plural: uma Bienal tem duas ou três
frentes de pagamento, e uma fila só é uma fila que não anda.
"""
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang
from markupsafe import Markup


class EventFair(models.Model):
    _inherit = 'event.fair'

    # QUEM opera, e não quantos caixas. Contar máquinas não diz nada; o nome
    # de quem está no balcão é o que aparece na tela do PDV, é por ele que se
    # acha o caixa no meio dos caixas da casa, e é ele que responde pela
    # gaveta. Um operador, um caixa.
    cashier_ids = fields.One2many(
        'event.fair.cashier', 'fair_id', string='Operators')
    # O DESCONTO DA FEIRA é um número do evento, decidido por quem monta, e
    # não algo que cada um resolve no balcão. Ele vira o botão de desconto do
    # caixa, com esse percentual pronto.
    discount_pc = fields.Float(
        string='Fair discount (%)', digits=(5, 2), default=0.0,
        help="The discount this event practises. It becomes the discount "
             "button at the counter, already set. Operators can only apply "
             "this one; giving more is a manager's call.")
    pos_count = fields.Integer(
        string='Cash registers', compute='_compute_pos_count',
        help="One register per operator.")
    pos_config_ids = fields.One2many(
        'pos.config', 'fair_id', string='Registers')
    pos_picking_type_ids = fields.One2many(
        'stock.picking.type', 'fair_id', string='Register operations')
    # O primeiro caixa, para quem só tem um -- que é o caso comum. Serve à
    # ficha e aos atalhos; quem precisa de todos usa o One2many.
    pos_config_id = fields.Many2one(
        'pos.config', string='Cash register', compute='_compute_pos_first')
    pos_picking_type_id = fields.Many2one(
        'stock.picking.type', string='Register operation',
        compute='_compute_pos_first')
    pos_open_count = fields.Integer(
        string='Registers open', compute='_compute_pos')
    pos_order_count = fields.Integer(
        string='Register sales', compute='_compute_pos')
    pos_amount_total = fields.Monetary(
        string='Sold at the register', compute='_compute_pos',
        currency_field='company_currency_id')
    company_currency_id = fields.Many2one(
        related='company_id.currency_id', string='Currency')

    # A ABA DAS COMISSÕES lê as mesmas pessoas por outro campo, só para ter
    # colunas próprias: aqui é dinheiro, ali é quem opera o quê.
    commission_line_ids = fields.One2many(
        'event.fair.cashier', 'fair_id', string='Commissions')
    commission_total = fields.Monetary(
        string='Commission', currency_field='company_currency_id',
        compute='_compute_comissoes')
    daily_total = fields.Monetary(
        string='Dailies', currency_field='company_currency_id',
        compute='_compute_comissoes')
    loss_total = fields.Monetary(
        string='Losses at cost', currency_field='company_currency_id',
        compute='_compute_comissoes')
    team_loss_total = fields.Monetary(
        string='Split with the team', currency_field='company_currency_id',
        compute='_compute_comissoes',
        help="The part of the losses that vanished under the team's watch. "
             "What never arrived is not theirs, and is not split.")
    payout_total = fields.Monetary(
        string='To pay', currency_field='company_currency_id',
        compute='_compute_comissoes')
    bill_count = fields.Integer(compute='_compute_comissoes')
    bills_pending = fields.Integer(
        string='Bills missing', compute='_compute_comissoes',
        help="People with something to receive and no bill yet. It is what "
             "makes the catch-up button appear.")

    # --- o que o evento CUSTOU, e se ele deu dinheiro --------------------
    #
    # "É muito difícil saber se um evento deu dinheiro. Temos o analítico,
    # mas ter uma estrutura para captar isso direto na fonte é melhor -- na
    # mão do nosso comercial."
    #
    # As contas da equipe caem aqui sozinhas; o resto -- frete especial, taxa
    # de estande, diária da van, hospedagem -- se lança na aba, e o analítico
    # do evento vai junto.
    bill_ids = fields.One2many(
        'account.move', 'fair_id', string='Costs',
        domain=[('move_type', 'in', ('in_invoice', 'in_refund'))])
    cost_total = fields.Monetary(
        string='Cost', currency_field='company_currency_id',
        compute='_compute_resultado',
        help="Everything the event is paying for: the team's bills and every "
             "other cost booked on it.")
    cogs_total = fields.Monetary(
        string='Cost of books sold', currency_field='company_currency_id',
        compute='_compute_resultado',
        help="What the copies sold at the register cost the house.")
    # A EQUIPE NO SALDO DESDE O PRIMEIRO DIA (15/11/2026). A comissão só
    # aparecia depois do Retorno, quando a conta nascia -- e não nascia se
    # faltasse configuração. O dono abriu o Saldo de uma feira retornada e
    # perguntou "aqui deveria aparecer a comissão". Agora a linha vem da
    # escala; existindo a conta, vale a conta (o financeiro pode tê-la
    # ajustado). As contas da equipe saem de "Despesas" para não contar duas
    # vezes.
    team_cost_total = fields.Monetary(
        string='Team (commission and dailies)',
        currency_field='company_currency_id', compute='_compute_resultado',
        help="What the house pays the event team: commission and dailies, "
             "less their share of the losses. Counted from the team list "
             "while the fair is on; once the team bills exist, their amount.")
    result_total = fields.Monetary(
        string='Result', currency_field='company_currency_id',
        compute='_compute_resultado',
        help="Sold at the register, minus what those books cost, minus the "
             "event's own costs. It answers the question the owner asks: did "
             "the fair make money?")

    @api.depends('bill_ids.amount_total', 'bill_ids.state',
                 'pos_amount_total', 'pos_config_ids',
                 'cashier_ids.net_amount', 'cashier_ids.bill_id.amount_total',
                 'cashier_ids.bill_id.state')
    def _compute_resultado(self):
        for fair in self:
            da_equipe = fair.cashier_ids.bill_id.filtered(
                lambda c: c.state != 'cancel')
            contas = fair.bill_ids.filtered(
                lambda c: c.state != 'cancel') - da_equipe
            # Nota de crédito de fornecedor devolve dinheiro: entra com sinal.
            fair.cost_total = sum(
                c.amount_total * (-1 if c.move_type == 'in_refund' else 1)
                for c in contas)
            fair.team_cost_total = sum(
                operador.bill_id.amount_total
                if operador.bill_id in da_equipe else operador.net_amount
                for operador in fair.cashier_ids)
            fair.cogs_total = fair._custo_do_que_vendeu()
            fair.result_total = (fair.pos_amount_total - fair.cogs_total
                                 - fair.team_cost_total - fair.cost_total)

    def _custo_do_que_vendeu(self):
        """O custo dos exemplares que passaram pelo caixa.

        É o que separa "a feira pagou as próprias despesas" de "a feira deu
        lucro" -- e a segunda é a pergunta que o dono faz. O custo é o do
        produto no momento da leitura; feira é evento curto, e guardar
        custo congelado por linha seria precisão que ninguém usa.
        """
        self.ensure_one()
        configs = self.with_context(active_test=False).pos_config_ids
        if not configs:
            return 0.0
        agrupado = self.env['pos.order.line'].sudo()._read_group(
            [('order_id.config_id', 'in', configs.ids),
             ('order_id.state', '!=', 'cancel')],
            ['product_id'], ['qty:sum'])
        # O custo é POR EMPRESA no 19: o da empresa da feira, e não o da
        # empresa ativa de quem abre a tela (15/11/2026).
        return sum(produto.with_company(self.company_id).standard_price * qtd
                   for produto, qtd in agrupado)

    def action_view_balance(self):
        """A conta do saldo inteira, numa janela: o que vendeu, o que custou."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Balance of %s', self.display_name),
            'res_model': 'event.fair',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref(
                'liber_fairs_pos.view_event_fair_balance_form').id, 'form')],
            'target': 'new',
        }

    def action_view_bills(self):
        """A lista das despesas do evento, aberta pela janela do Saldo.

        O botão mostra o SALDO, e quem clica num número quer ver de onde ele
        sai. Sem despesa lançada a lista vinha vazia e muda ("cliquei e não
        aparece nada", 15/11/2026). A tela vazia agora mostra a conta.
        """
        self.ensure_one()
        def dinheiro(valor):
            return formatLang(self.env, valor,
                              currency_obj=self.company_currency_id)
        ajuda = Markup(
            '<p class="o_view_nocontent_smiling_face">%s</p><p>%s</p><p>%s</p>'
        ) % (
            _("No expenses recorded for this event yet"),
            _("Balance: sold at the register %(vendido)s, minus the cost of "
              "the books sold %(livros)s, minus the team %(equipe)s, minus "
              "the expenses %(despesas)s, equals %(saldo)s.",
              vendido=dinheiro(self.pos_amount_total),
              livros=dinheiro(self.cogs_total),
              equipe=dinheiro(self.team_cost_total),
              despesas=dinheiro(self.cost_total),
              saldo=dinheiro(self.result_total)),
            _("To record an expense of the event (freight, stand, travel), "
              "click New: the bill comes already linked to it."),
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Costs of %s', self.display_name),
            'help': ajuda,
            'res_model': 'account.move',
            'view_mode': 'list,form',
            # SÓ O QUE FORMA A LINHA "DESPESAS" DO SALDO (15/11/2026). Pela feira
            # apenas, vinham a nota fiscal de retorno (remessa, não despesa) e
            # as contas da equipe, que no Saldo têm linha própria.
            'domain': [('fair_id', '=', self.id),
                       ('move_type', 'in', ('in_invoice', 'in_refund')),
                       ('id', 'not in', self.cashier_ids.bill_id.ids)],
            'context': {
                'default_move_type': 'in_invoice',
                'default_fair_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    def action_add_cost(self):
        """Uma conta a pagar já apontada para o evento."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cost of %s', self.display_name),
            'res_model': 'account.move',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_move_type': 'in_invoice',
                'default_fair_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    @api.depends('cashier_ids.net_amount', 'cashier_ids.bill_id',
                 'loss_ids.value', 'loss_ids.charged_to_team')
    def _compute_comissoes(self):
        for fair in self:
            equipe = fair.cashier_ids
            fair.commission_total = sum(equipe.mapped('commission_amount'))
            fair.daily_total = sum(equipe.mapped('daily_amount'))
            fair.loss_total = sum(fair.loss_ids.mapped('value'))
            fair.team_loss_total = sum(fair.loss_ids.filtered(
                'charged_to_team').mapped('value'))
            fair.payout_total = sum(equipe.mapped('net_amount'))
            fair.bill_count = len(equipe.mapped('bill_id'))
            # Quem tem a receber e ainda não tem conta. As contas nascem no
            # fechamento; quem preencher comissão DEPOIS disso ficaria sem a
            # dele, e sem porta nenhuma para pedir -- foi o que a remoção do
            # botão tinha criado.
            fair.bills_pending = len(equipe.filtered(
                lambda o: not o.bill_id and o.net_amount > 0))

    def action_generate_bills(self):
        """Uma conta a pagar por pessoa, com o evento no nome e no analítico.

        Só depois que o evento voltou: o rateio da perda depende do que a
        conferência do retorno apurou, e pagar antes seria pagar por cima de
        um número que ainda vai mudar.
        """
        self.ensure_one()
        if self.state != 'returned':
            raise UserError(_(
                "%s has not come home yet. The loss share is only known "
                "after the return is checked, and paying before that is "
                "paying over a number that will still change.",
                self.display_name))
        if self._retorno_pendente_no_deposito():
            raise UserError(_(
                "The warehouse has not checked what came back from %s yet. "
                "Copies can still go missing on the way, and the team bills "
                "wait for that count.", self.display_name))
        produto = self.company_id.fair_service_product_id
        if not produto:
            raise UserError(_(
                "Set the service that pays the event team in Settings: the "
                "bill needs a line, and inventing one here would put the "
                "cost in the wrong account."))
        analitico = self._get_analytic_account()
        contas = self.env['account.move']
        for operador in self.cashier_ids:
            if operador.bill_id or operador.net_amount <= 0:
                continue
            conta = self.env['account.move'].create({
                'move_type': 'in_invoice',
                # O EVENTO no documento, e não só no analítico: é o que põe a
                # conta na aba de Custos e a faz somar no resultado.
                'fair_id': self.id,
                'partner_id': operador.partner_id.id,
                'invoice_date': fields.Date.context_today(self),
                'ref': _('Team settlement — %(feira)s — %(pessoa)s',
                         feira=self.display_name,
                         pessoa=operador.partner_id.name),
                'company_id': self.company_id.id,
                'invoice_line_ids': operador._linhas_da_conta(
                    produto, analitico),
            })
            operador.sudo().bill_id = conta.id
            contas |= conta
        if contas:
            self.message_post(body=_(
                "%(quantos)s bill(s) created for the team of %(feira)s, "
                "totalling %(total)s.",
                quantos=len(contas), feira=self.display_name,
                total=sum(contas.mapped('amount_total'))))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Team bills'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in',
                        self.cashier_ids.mapped('bill_id').ids)],
        }

    def _retorno_pendente_no_deposito(self):
        """As chegadas de volta que o depósito ainda não conferiu."""
        self.ensure_one()
        return self.picking_ids.filtered(
            lambda p: p.fair_operation == 'return'
            and p.state not in ('done', 'cancel'))

    def _retorno_conferido_no_deposito(self):
        """O depósito conferiu a última volta: agora a equipe tem conta."""
        prontas = self.filtered(
            lambda f: f.state == 'returned'
            and not f._retorno_pendente_no_deposito())
        prontas._contas_da_equipe_no_fechamento()

    def _contas_da_equipe_no_fechamento(self):
        """Encerrar o evento já deixa as contas da equipe prontas.

        Em RASCUNHO, sempre: criar conta a pagar não é pagar, e é o
        financeiro que confere e lança. O que se evita aqui é o esquecimento
        -- a equipe foi embora, o evento fechou, e três semanas depois
        alguém pergunta da diária.

        Quem ainda não tem número (comissão e diária em branco) não gera
        conta nenhuma: o botão da aba Comissões continua ali para quando os
        números forem preenchidos.
        """
        for fair in self:
            if not fair.cashier_ids.filtered(lambda c: c.net_amount > 0):
                continue
            if not fair.company_id.fair_service_product_id:
                # Antes pulava CALADO (15/11/2026): o evento voltava, a
                # comissão ficava sem conta e ninguém era avisado.
                fair.message_post(body=_(
                    "The team bills were not created: %(empresa)s has no "
                    "service that pays the event team. Set it in Settings > "
                    "Fairs, then use the button in the Commissions tab.",
                    empresa=fair.company_id.name))
                continue
            try:
                with self.env.cr.savepoint():
                    fair.action_generate_bills()
            except Exception as erro:              # noqa: BLE001
                # Faltou configuração ou o contábil recusou: o evento VOLTA
                # do mesmo jeito. Estoque não espera contabilidade.
                fair.message_post(body=_(
                    "The team bills were not created automatically: %(erro)s "
                    "Use the button in the Commissions tab once it is "
                    "sorted.", erro=str(erro)[:200]))
        return True

    # NOME PRÓPRIO (15/11/2026). Chamava-se `action_view_bills`, como o
    # botão do Saldo lá em cima, e o Python fica com a ÚLTIMA definição: o
    # Saldo abria as contas da equipe, vazias até o Retorno, e o dono
    # clicava e "não aparecia nada".
    def action_view_team_settlement(self):
        """O acerto de cada pessoa, durante a feira e depois dela."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Team settlement of %s', self.display_name),
            'res_model': 'event.fair.cashier',
            'view_mode': 'list',
            'views': [(self.env.ref(
                'liber_fairs_pos.view_event_fair_cashier_settlement_list').id,
                'list')],
            'domain': [('fair_id', '=', self.id)],
        }

    def action_view_team_bills(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Team bills'),
            'help': Markup(
                '<p class="o_view_nocontent_smiling_face">%s</p><p>%s</p>') % (
                _("The team bills are created when the event comes home"),
                _("Until then, the amount in the balance comes from the "
                  "Commissions tab: commission on each register, dailies, "
                  "less the share of the losses.")),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in',
                        self.cashier_ids.mapped('bill_id').ids)],
        }

    @api.depends('cashier_ids')
    def _compute_pos_count(self):
        for fair in self:
            fair.pos_count = len(fair.cashier_ids)

    @api.depends('pos_config_ids', 'pos_picking_type_ids')
    def _compute_pos_first(self):
        for fair in self:
            fair.pos_config_id = fair.pos_config_ids[:1]
            fair.pos_picking_type_id = fair.pos_picking_type_ids[:1]

    @api.depends('pos_config_ids')
    def _compute_pos(self):
        for fair in self:
            # Conta também o caixa arquivado: a feira que voltou continua
            # tendo vendido o que vendeu.
            configs = fair.with_context(active_test=False).pos_config_ids
            pedidos = self.env['pos.order'].search(
                [('config_id', 'in', configs.ids)]) if configs \
                else self.env['pos.order']
            fair.pos_order_count = len(pedidos)
            fair.pos_amount_total = sum(pedidos.mapped('amount_total'))
            fair.pos_open_count = len(configs.filtered('active'))

    # --- abrir -----------------------------------------------------------
    def action_open_pos(self):
        """Abre (ou reabre) os caixas desta feira e leva para eles."""
        self.ensure_one()
        if self.state in ('draft', 'returned'):
            raise UserError(_(
                "The register opens for a fair that is planned or already on "
                "the road. %s is not.", self.display_name))
        if not self.cashier_ids:
            raise UserError(_(
                "Say who works the counter first: add at least one operator "
                "in the Registers tab of %s. A register with nobody on it is "
                "a machine, not a cash register.", self.display_name))
        # ARQUIVADO NÃO APARECE NO One2many, e é por isso que aqui se lê com
        # `active_test=False`: sem isso, uma feira que voltou (caixas
        # arquivados) e foi reaberta criaria caixas NOVOS por cima dos
        # antigos, com série nova e histórico partido.
        todos = self.with_context(active_test=False)
        arquivados = todos.pos_config_ids.filtered(lambda c: not c.active)
        if arquivados:
            arquivados.sudo().write({'active': True})
            todos.pos_picking_type_ids.filtered(
                lambda t: not t.active).sudo().write({'active': True})
            # A gaveta foi devolvida no retorno: o caixa reaberto pega outra.
            for caixa in arquivados.filtered(
                    lambda c: not c.payment_method_ids.filtered(
                        'is_cash_count')):
                caixa.sudo().payment_method_ids = [Command.link(
                    self.company_id._fair_free_drawer().id)]
            # E as outras formas de hoje: o PIX que a empresa passou a
            # aceitar depois que esta feira voltou também vale para ela.
            self.company_id._fair_sync_payment_methods()
        for operador in todos.cashier_ids.filtered(
                lambda c: not c.pos_config_id):
            caixa = self._criar_caixa(operador)
            operador.pos_config_id = caixa
            caixa.sudo().fair_cashier_id = operador.id
        self._liberar_titulos_no_pdv()
        self.invalidate_recordset(['pos_config_ids', 'pos_config_id'])
        caixas = self.pos_config_ids
        if len(caixas) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Cash register'),
                'res_model': 'pos.config',
                'res_id': caixas.id,
                'view_mode': 'form',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cash registers'),
            'res_model': 'pos.config',
            'view_mode': 'kanban,list,form',
            'domain': [('fair_id', '=', self.id)],
        }

    def _rotulo_caixa(self, operador):
        """O nome que a pessoa lê no cartão do PDV: feira e operador.

        Quem abre o Ponto de Venda procura a FEIRA -- e, dentro dela, o seu
        caixa. Numerar ("#1", "#2") obrigava a lembrar de cabeça qual número
        era o seu; o nome de quem opera não precisa ser lembrado.
        """
        self.ensure_one()
        return '%s - %s' % (self.name, operador.name)

    def _criar_caixa(self, operador):
        """A operação aponta para a MESA, e é isso que faz o PDV honesto."""
        self.ensure_one()
        company = self.company_id
        warehouse = company._fair_warehouse()
        if not warehouse:
            raise UserError(_(
                "%s has no warehouse, and the register needs one to hang "
                "the operation on.", company.display_name))
        # As formas de pagamento NÃO ficam por conta do PDV: deixado a si, ele
        # dá Dinheiro só ao primeiro caixa da empresa, e esse sem conta de
        # sobra e falta, que é o erro do núcleo na hora de abrir (ver
        # `res_company.py`). Falhar aqui, com o nome do que falta, é melhor
        # do que aquele erro três telas adiante.
        faltando = company._fair_register_missing()
        if faltando:
            raise UserError(_(
                "%(empresa)s is not set up for fair registers yet. Fill in "
                "%(campos)s under Inventory > Configuration > Settings > "
                "Fair registers.",
                empresa=company.display_name, campos=', '.join(faltando)))
        # A série é POR CAIXA, e isso não é capricho. Dois caixas com o mesmo
        # `sequence_code` compartilham o prefixo do nome da transferência, e o
        # segundo colide no `stock_picking_name_uniq` do primeiro -- doença
        # que a casa já conhece na série COM/IN. O número inicial vem de
        # `_fair_series_start`, que começa adiante do maior já existente.
        codigo = (self.code or str(self.id)).replace('/', '')
        # A série é por CAIXA, e o desempate é o id do operador: dois caixas
        # da mesma feira com o mesmo prefixo colidiriam no nome da
        # transferência.
        if len(self.cashier_ids) > 1:
            codigo = '%s-%d' % (codigo, operador.id)
        prefixo = 'FEIRA/PDV/%s/' % codigo
        sequencia = self.env['ir.sequence'].sudo().create({
            'name': _('Fair register %s', codigo),
            'prefix': prefixo,
            'padding': 5,
            'company_id': company.id,
            'number_next': company._fair_series_start(prefixo),
        })
        rotulo = self._rotulo_caixa(operador)
        tipo = self.env['stock.picking.type'].sudo().create({
            'name': _('Register — %s', rotulo),
            'code': 'outgoing',
            'sequence_id': sequencia.id,
            'sequence_code': 'PDV%s' % codigo,
            'company_id': company.id,
            'warehouse_id': warehouse.id,
            'fair_id': self.id,
            'is_fair_register': True,
            'default_location_src_id': self._get_stock_location().id,
            'default_location_dest_id': self.env.ref(
                'stock.stock_location_customers').id,
        })
        # A gaveta é EMPRESTADA: um diário por caixa encheria a Contabilidade
        # de diários mortos. Ver `res_company._fair_free_drawer`.
        dinheiro = company._fair_free_drawer()
        vals = {
            'name': rotulo,
            'company_id': company.id,
            'picking_type_id': tipo.id,
            'fair_id': self.id,
            'payment_method_ids': [Command.set(
                (dinheiro | company.fair_payment_method_ids).ids)],
        }
        vals.update(self._desconto_do_caixa(operador))
        config = self.env['pos.config'].sudo().with_company(company).create(
            vals)
        # O diário de vendas do PDV nasce sem conta de receita, e é nele que
        # o fechamento cai quando o livro não tem receita própria.
        company._fair_fill_cash_journals()
        self.message_post(body=_(
            "%(feira)s — cash register %(caixa)s opened. It sells from the "
            "table, not from the warehouse.",
            feira=self.display_name, caixa=config.name))
        return config

    def _get_pricelist(self):
        """A lista de preços da feira: o desconto JÁ NO PREÇO.

        Botão de desconto é outra coisa -- é alguém apertar, título a título.
        O desconto de feira não é isso: é o preço que a feira pratica, e o
        balcão tem de mostrá-lo pronto, para o cliente e para quem vende.
        Uma regra global de percentual resolve, e vale para todo o catálogo
        da mesa.
        """
        self.ensure_one()
        if not self.discount_pc:
            return self.env['product.pricelist']
        nome = _('%(feira)s (-%(pc)s%%)',
                 feira=self.code or self.name, pc=self.discount_pc)
        lista = self.env['product.pricelist'].sudo().search([
            ('fair_id', '=', self.id)], limit=1)
        if not lista:
            lista = self.env['product.pricelist'].sudo().create({
                'name': nome,
                'company_id': self.company_id.id,
                'currency_id': self.company_id.currency_id.id,
                'fair_id': self.id,
            })
        else:
            lista.write({'name': nome})
        regra = lista.item_ids[:1]
        vals = {
            'pricelist_id': lista.id,
            'applied_on': '3_global',
            'compute_price': 'percentage',
            'percent_price': self.discount_pc,
        }
        if regra:
            regra.sudo().write(vals)
        else:
            self.env['product.pricelist.item'].sudo().create(vals)
        return lista

    def _desconto_do_caixa(self, operador):
        """O desconto deste caixa, conforme quem opera.

        Duas coisas diferentes, e a diferença é a regra da casa:

          - o PREÇO já sai com o desconto da feira, pela lista de preços.
            Ninguém precisa lembrar de apertar nada, e o cliente vê o preço
            certo;
          - `manual_discount` é a linha em branco, onde se digita um desconto
            a mais. Essa é do GERENTE. O assistente não digita desconto.

        Sem isso, ou ninguém dá desconto, ou todo mundo dá o que quiser -- e a
        segunda hipótese é dinheiro saindo pela porta.
        """
        self.ensure_one()
        gerente = operador.role == 'manager'
        vals = {'manual_discount': gerente}
        lista = self._get_pricelist()
        if lista:
            vals.update({
                'use_pricelist': True,
                'pricelist_id': lista.id,
                'available_pricelist_ids': [(6, 0, lista.ids)],
            })
        return vals

    def _sincronizar_desconto(self):
        """Muda o desconto do evento, muda o de cada caixa aberto."""
        for fair in self:
            for operador in fair.with_context(
                    active_test=False).cashier_ids.filtered('pos_config_id'):
                caixa = operador.pos_config_id
                if not caixa.active:
                    continue
                aberto = self.env['pos.session'].search_count(
                    [('config_id', '=', caixa.id), ('state', '!=', 'closed')])
                if aberto:
                    # O PDV recusa mexer em caixa vendendo, e com razão.
                    fair.message_post(body=_(
                        "%(caixa)s is selling right now: the new discount "
                        "only reaches it after the register closes.",
                        caixa=caixa.name))
                    continue
                caixa.sudo().write(fair._desconto_do_caixa(operador))
        return True

    def _liberar_titulos_no_pdv(self):
        """Põe a GRADE no balcão, e só a grade.

        Duas coisas, e as duas por experiência de tela. A primeira é a
        marca `available_in_pos`: sem ela o livro não aparece, e a equipe
        abriria o caixa na feira para encontrar a tela vazia. A segunda é o
        recorte por categoria de PDV: sem ele o balcão abre com o CATÁLOGO
        INTEIRO da empresa, e quem está na praça tem de procurar catorze
        títulos no meio de milhares. Uma mesa de feira é uma mesa; o balcão
        tem de mostrar o que está em cima dela.

        A categoria é por feira, porque duas feiras simultâneas têm mesas
        diferentes -- mas é a MESMA para os caixas de uma feira, que vendem
        da mesma mesa.
        """
        self.ensure_one()
        produtos = self.line_ids.mapped('product_id.product_tmpl_id')
        if not produtos:
            return produtos
        rotulo = _('Fair %s', self.code or self.name)
        categoria = self.env['pos.category'].sudo().search(
            [('name', '=', rotulo)], limit=1)
        if not categoria:
            categoria = self.env['pos.category'].sudo().create(
                {'name': rotulo})
        produtos.sudo().write({
            'available_in_pos': True,
            'pos_categ_ids': [(4, categoria.id)],
        })
        # Caixa COM SESSÃO ABERTA não se mexe, e o PDV tem razão: mudar o
        # sortimento no meio do turno é mudar a mesa embaixo de quem está
        # vendendo. Abrir um segundo caixa numa feira que já vende passava
        # por aqui e morria na trava do núcleo.
        abertos = self.env['pos.session'].sudo().search([
            ('config_id', 'in', self.pos_config_ids.ids),
            ('state', '!=', 'closed')]).mapped('config_id')
        alvo = self.pos_config_ids - abertos
        if alvo:
            alvo.sudo().write({
                'limit_categories': True,
                'iface_available_categ_ids': [(6, 0, categoria.ids)],
            })
        self._avisar_titulos_sem_receita(produtos)
        return produtos

    def _avisar_titulos_sem_receita(self, produtos):
        """Avisa cedo o que só apareceria com dinheiro na gaveta.

        Fechar a sessão do PDV é lançamento contábil, e o núcleo recusa
        fechá-la se um título vendido não tem conta de receita -- nem no
        produto, nem na categoria dele. O erro nasce no PIOR momento: no fim
        da feira, na hora de encerrar. Aqui ele vira aviso no histórico, com
        os nomes, enquanto ainda há tempo de configurar.

        É aviso, não trava: quem está na praça não resolve plano de contas, e
        barrar a abertura do caixa por isso seria a contabilidade impedindo a
        venda.
        """
        self.ensure_one()
        company = self.company_id
        # A CONTA DA EMPRESA COBRE (14/11/2026). Desde 03/11 a "conta de
        # receita das vendas" dos caixas de feira é a conta padrão do diário
        # de cada caixa, e é ela que o fechamento usa para título sem conta
        # própria. Com ela configurada -- e sem ela nenhum caixa nasce --, o
        # aviso era alarme falso: dizia que o caixa não fecharia, e fechava.
        if company.fair_income_account_id:
            return produtos.browse()
        sem_conta = produtos.with_company(company).filtered(
            lambda p: not p.property_account_income_id
            and not p.categ_id.property_account_income_categ_id)
        if not sem_conta:
            return sem_conta
        nomes = ', '.join(sem_conta[:8].mapped('name'))
        if len(sem_conta) > 8:
            nomes += _(' and %s more', len(sem_conta) - 8)
        self.message_post(body=_(
            "%(feira)s — heads up: %(quantos)s titles have no income account "
            "(neither on the product nor on its category): %(nomes)s. The "
            "register sells them, but it will refuse to CLOSE at the end of "
            "the fair until an account is set.",
            feira=self.display_name, quantos=len(sem_conta), nomes=nomes))
        return sem_conta

    def action_view_pos_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Register sales'),
            'res_model': 'pos.order',
            'view_mode': 'list,form',
            'domain': [('config_id', 'in', self.with_context(
                active_test=False).pos_config_ids.ids)],
        }

    def action_view_sales_by_title(self):
        """O que a feira vendeu, por dia e por título (25/11/2026).

        "Vendas no caixa" mostra os pedidos, caixa a caixa, e não os livros.
        Aqui é a Análise de pedidos do próprio PDV recortada nos caixas desta
        feira: dia nas linhas, título dentro do dia, quantidade e valor.

        Sem campo nem modelo novo, de propósito: pedido feito com a feira na
        rua, e as instâncias do Mac leem um clone só -- código que um
        reinício do prod carregue sem `-u` não pode quebrar nada.
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sales by day and title'),
            'res_model': 'report.pos.order',
            'view_mode': 'pivot,graph,list',
            'views': [
                (self.env.ref('liber_fairs_pos.%s' % xmlid).id, tipo)
                for xmlid, tipo in (
                    ('view_report_pos_order_pivot_fair', 'pivot'),
                    ('view_report_pos_order_graph_fair', 'graph'),
                    ('view_report_pos_order_list_fair', 'list'))
            ],
            'search_view_id': [self.env.ref(
                'liber_fairs_pos.view_report_pos_order_search_fair').id],
            'domain': [('config_id', 'in', self.with_context(
                active_test=False).pos_config_ids.ids)],
            'context': {'group_by': [], 'fair_short_title': True},
        }

    # --- fechar ----------------------------------------------------------
    def action_return(self):
        """Pedir o retorno fecha os caixas, e nessa ordem.

        Antes de contar a mesa: sessão aberta ainda pode registrar venda, e
        venda lançada depois da contagem faria o retorno pedir livro que já
        saiu. Fechar é ato de caixa, com lançamento contábil -- e é por isso
        que ele acontece aqui, no clique de quem encerra a feira, e não
        escondido no meio do movimento de estoque.
        """
        self._fechar_caixas()
        res = super().action_return()
        return self._saida_limpa_da_praca(res)

    def _saida_limpa_da_praca(self, res):
        """Quem retornou e perdeu o acesso ali mesmo não fica numa tela morta.

        O Retorno é do supervisor (decisão do dono em 14/11/2026: ele está na
        praça quando a feira acaba). Só que o mesmo clique tira o acesso
        dele, e a tela tentava recarregar a feira e dava "sem permissão" em
        sequência. Agora ele recebe o aviso e vai para Mensagens, que é o que
        sobra para ele. Quem ainda trabalha outra feira aberta segue onde
        está.
        """
        usuario = self.env.user
        if self.env.is_superuser() \
                or usuario.has_group('liber_fairs.group_fair_user') \
                or usuario.has_group('liber_fairs_pos.group_fair_cashier'):
            return res
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'info',
                'sticky': True,
                'title': _("Fair closed"),
                'message': _(
                    "The goods are on their way back to the warehouse, and "
                    "your access to this event has ended."),
                'next': self.env['ir.actions.actions']._for_xml_id(
                    'mail.action_discuss'),
            },
        }

    def _fechar_caixas(self):
        """Fecha as sessões abertas dos caixas desta feira.

        A contagem de dinheiro fica igual ao esperado, como no fechamento
        diário da mesa: quem tem divergência de caixa a lança no PDV, que é
        onde essa conversa acontece. Pedido em rascunho, sim, interrompe --
        é venda começada e não paga, e ninguém deve decidir isso por quem
        está no balcão.
        """
        for fair in self:
            todos = fair.with_context(active_test=False)
            sessoes = self.env['pos.session'].sudo().search([
                ('config_id', 'in', todos.pos_config_ids.ids),
                ('state', '!=', 'closed')])
            for sessao in sessoes:
                rascunhos = sessao.get_session_orders().filtered(
                    lambda o: o.state == 'draft')
                if rascunhos:
                    raise UserError(_(
                        "The register %(caixa)s of %(feira)s still has an "
                        "unpaid order. Finish or cancel it in the Point of "
                        "Sale, then ask for the return.",
                        caixa=sessao.config_id.name,
                        feira=fair.display_name))
                if sessao.config_id.cash_control:
                    sessao.cash_register_balance_end_real = \
                        sessao.cash_register_balance_end
                sessao.action_pos_session_closing_control()
                fair.message_post(body=_(
                    "%(feira)s — register %(caixa)s closed with the return.",
                    feira=fair.display_name, caixa=sessao.config_id.name))
        return True

    def write(self, vals):
        """O acesso da equipe segue o ESTADO do evento.

        Planejou, a equipe entra; voltou, a equipe sai. Amarrar no estado (e
        não no clique de um botão específico) cobre todos os caminhos --
        inclusive voltar ao rascunho, que também tira o acesso de gente que
        não vai mais trabalhar evento nenhum.
        """
        res = super().write(vals)
        if 'discount_pc' in vals:
            self._sincronizar_desconto()
        if 'state' in vals:
            self.with_context(active_test=False).cashier_ids \
                ._sincronizar_acesso()
        return res

    def unlink(self):
        """Soltar as amarras antes de apagar a feira.

        O caixa, a lista de preços e o tipo de operação apontam para a feira
        (e para a escala) de propósito, para o histórico não ir junto quando
        ela morre. Mas a chave estrangeira no banco nasceu sem `SET NULL` --
        e o resultado é apagar uma feira e levar um erro de banco que não diz
        nada a quem está na tela. Aqui as pontas são soltas antes.
        """
        todos = self.with_context(active_test=False)
        caixas = todos.pos_config_ids
        if caixas:
            caixas.sudo().write({'fair_id': False, 'fair_cashier_id': False})
        tipos = todos.pos_picking_type_ids
        if tipos:
            tipos.sudo().write({'fair_id': False})
        listas = self.env['product.pricelist'].sudo().search(
            [('fair_id', 'in', self.ids)])
        if listas:
            listas.write({'fair_id': False})
        return super().unlink()

    def _ao_retornar(self):
        """O que só faz sentido com a MERCADORIA de volta.

        Arquivar o caixa e deixar as contas da equipe prontas acontecia no
        clique de pedir o retorno -- quando a mesa ainda estava cheia e a
        conferência do armazém nem tinha começado. Agora acontece quando o
        evento fecha de verdade.
        """
        res = super()._ao_retornar()
        # As contas da equipe NÃO nascem mais aqui (15/11/2026, regra do
        # dono): "só depois do fechamento do retorno ao depósito, porque
        # livros podem sumir". Ver `_retorno_conferido_no_deposito`.
        # O caixa da feira que acabou SAI DA LISTA de quem opera PDV todo
        # dia: ele é arquivado, não apagado -- a venda que passou por ele
        # continua existindo, e é ela que diz quanto a feira rendeu.
        for fair in self:
            todos = fair.with_context(active_test=False)
            caixas, tipos = todos.pos_config_ids.ids, \
                todos.pos_picking_type_ids.ids
            if not caixas:
                continue
            # Lê com `active_test=False`, ESCREVE sem ele. O contexto viaja
            # para dentro da gravação, e a trava do PDV -- que recusa
            # arquivar a operação enquanto um caixa a usa -- passa a enxergar
            # como ativo o caixa que acabou de ser arquivado.
            configs = self.env['pos.config'].sudo().browse(caixas)
            # DEVOLVE a gaveta antes de arquivar: é ela que a próxima feira
            # vai usar. A venda que passou por ela não se perde -- o
            # pagamento guarda a forma, não o caixa.
            for config in configs:
                gavetas = config.payment_method_ids.filtered('fair_drawer')
                if gavetas:
                    config.payment_method_ids = [
                        Command.unlink(g.id) for g in gavetas]
            configs.write({'active': False})
            self.env['stock.picking.type'].sudo().browse(tipos).write(
                {'active': False})
        return res
