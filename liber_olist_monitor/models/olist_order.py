# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.fields import Domain

from . import monitor_rules


class OlistOrder(models.Model):
    _inherit = 'olist.order'

    monitor_etapa = fields.Selection(
        monitor_rules.ETAPAS, string="Etapa", compute='_compute_monitor',
        store=True, index=True,
        help="Onde o pedido está, pelas provas que o Odoo tem — não pela "
             "situação do Olist.\n"
             "• Aguardando pagamento: \"Em aberto\" no Olist, sem nota.\n"
             "• Pago, sem nota: pago e o Olist ainda não emitiu a nota.\n"
             "• Com nota, sem baixa: a nota saiu, mas a entrega da casa não "
             "foi validada no Odoo (ou nem existe).\n"
             "• Saiu parcial (backorder): parte foi despachada e o resto "
             "ficou numa backorder por validar.\n"
             "• Saiu, sem confirmação: a entrega foi validada aqui e o Olist "
             "não marcou Entregue.\n"
             "• Não entregue: o pacote voltou ou se perdeu.")
    monitor_desde = fields.Date(
        "Na etapa desde", compute='_compute_monitor', store=True)
    monitor_dias = fields.Integer(
        "Dias na etapa", compute='_compute_monitor', store=True,
        aggregator='avg',
        help="Dias na etapa atual. Em \"Com nota, sem baixa\" são dias "
             "úteis; nas demais, dias de calendário. Refeito todo dia.")
    monitor_atrasado = fields.Boolean(
        "Fora do prazo", compute='_compute_monitor', store=True, index=True,
        help="Passou do prazo da etapa, definido na conta Olist.")
    monitor_especial = fields.Boolean(
        "Especial", compute='_compute_monitor', store=True, index=True,
        help="Valor igual ou acima do limite da conta: cliente que fez um "
             "investimento maior e deve ser atendido primeiro.")
    monitor_gravidade = fields.Selection(
        monitor_rules.GRAVIDADES, string="Gravidade",
        compute='_compute_monitor', store=True, index=True,
        help="Urgência para o atendimento, vista por quem comprou.\n"
             "• Crítico: não entregue, ou pago há muitos dias (limite na "
             "conta Olist) sem o pacote sair.\n"
             "• Alerta: passou do prazo da etapa, ou é pedido especial ainda "
             "na casa.\n"
             "• No prazo: em andamento, dentro do prazo.\n"
             "• Aguardando o cliente: ainda não pagou.\n"
             "• Fechado, sem confirmação: saiu da casa e o Olist não "
             "confirmou a entrega.")
    monitor_espera = fields.Integer(
        "Espera (dias)", compute='_compute_monitor', store=True,
        aggregator='avg',
        help="Dias desde a compra: o relógio de quem comprou, não o da "
             "etapa. Na linha do grupo aparece a média.")
    monitor_motivo = fields.Char(
        "Motivo", compute='_compute_monitor', store=True)
    monitor_em_andamento = fields.Boolean(
        "Em andamento", compute='_compute_monitor', store=True, index=True)
    monitor_cor = fields.Integer(
        "Cor no quadro", compute='_compute_monitor', store=True,
        help="A cor do cartão no quadro: vermelho Crítico, laranja Alerta, "
             "verde No prazo, azul Aguardando o cliente; sem cor o que já "
             "saiu da casa.")

    # A coluna do quadro: livre, da equipe. Não muda etapa nem gravidade —
    # arrastar um cartão é dizer o que se está fazendo com o pedido.
    monitor_coluna_id = fields.Many2one(
        'olist.order.coluna', string="Coluna", copy=False, index=True,
        tracking=True, ondelete='set null',
        group_expand='_monitor_colunas_todas',
        help="A coluna do quadro em que a equipe pôs o pedido. As colunas "
             "são criadas no próprio quadro (ou em Configurações ‣ Colunas "
             "do quadro) e não mudam a etapa nem a gravidade.")

    def _monitor_colunas_todas(self, colunas, domain):
        """Mostra toda coluna no quadro, mesmo a vazia — como no Projeto."""
        return colunas.search([])

    def _open_groups(self, *, records_opening_info, groups, groupby,
                     auto_unfold, opening_info, unfold_read_default_limit,
                     parent_opening_info, parent_group_domain, **kwargs):
        """Abre o grupo "Sem coluna" no quadro.

        O Odoo dobra sempre o grupo vazio de um many2one. No Projeto isso é
        raro; aqui é o começo de tudo — todo pedido nasce sem coluna, e o
        quadro abriria com os cartões escondidos. Só na carga automática e se
        ninguém dobrou o grupo à mão (aí vale o `opening_info`).
        """
        super()._open_groups(
            records_opening_info=records_opening_info, groups=groups,
            groupby=groupby, auto_unfold=auto_unfold,
            opening_info=opening_info,
            unfold_read_default_limit=unfold_read_default_limit,
            parent_opening_info=parent_opening_info,
            parent_group_domain=parent_group_domain, **kwargs)
        if groupby != ['monitor_coluna_id'] or not auto_unfold or opening_info:
            return
        abertos = {id(info['group']) for info in records_opening_info}
        for grupo in groups:
            if not grupo['monitor_coluna_id'] and id(grupo) not in abertos:
                records_opening_info.append({
                    'domain': parent_group_domain
                    & Domain(grupo['__extra_domain']),
                    'limit': unfold_read_default_limit,
                    'offset': 0,
                    'group': grupo,
                })

    # ------------------------------------------------------------------
    # A baixa manual. Nem tudo o que a regra deixa na fila é trabalho: o
    # pedido "Em aberto" de dois meses atrás é um carrinho que ninguém pagou,
    # e não vai sair dali sozinho (150 assim no prod em 12/12/2026). A baixa
    # tira o pedido da fila SEM arquivá-lo — arquivar o esconderia de todas
    # as telas do Olist, e o que se quer é só parar de vê-lo aqui.
    monitor_baixa = fields.Boolean(
        "Baixa manual", copy=False, readonly=True, index=True,
        help="Alguém da casa tirou este pedido da fila do acompanhamento. "
             "Se o Olist mudar a situação dele depois, a baixa cai sozinha "
             "e o pedido volta à fila.")
    monitor_baixa_por = fields.Many2one(
        'res.users', string="Baixa por", copy=False, readonly=True)
    monitor_baixa_em = fields.Datetime(
        "Baixa em", copy=False, readonly=True)

    def action_monitor_baixa(self):
        """Tira os pedidos selecionados da fila do acompanhamento."""
        self.write({'monitor_baixa': True,
                    'monitor_baixa_por': self.env.user.id,
                    'monitor_baixa_em': fields.Datetime.now()})
        return True

    def action_monitor_reabrir(self):
        """Desfaz a baixa: o pedido volta a ser classificado pela regra."""
        self.write({'monitor_baixa': False, 'monitor_baixa_por': False,
                    'monitor_baixa_em': False})
        return True

    def write(self, vals):
        # A baixa foi dada sobre o que se sabia. Situação nova no Olist (o
        # cliente pagou, o pacote voltou) é fato novo: o pedido reaparece,
        # em vez de ficar escondido por uma decisão que já não vale.
        if 'situacao' in vals and 'monitor_baixa' not in vals:
            mudaram = self.filtered(
                lambda p: p.monitor_baixa
                and (p.situacao or '') != (vals['situacao'] or ''))
            if mudaram:
                super(OlistOrder, mudaram).write({
                    'monitor_baixa': False, 'monitor_baixa_por': False,
                    'monitor_baixa_em': False})
        return super().write(vals)

    def _monitor_ficha(self):
        """A ficha de bonificação do pedido, se o liber_olist_bonus existir."""
        self.ensure_one()
        if 'bonus_id' not in self._fields:
            return False
        return self.bonus_id

    def _monitor_depends(self):
        campos = [
            'situacao', 'xml_status', 'data_pedido', 'data_faturamento',
            'data_entrega', 'valor', 'valor_frete', 'codigo_rastreamento',
            'e_bonificacao', 'monitor_baixa', 'monitor_baixa_por',
            'sale_order_id.picking_ids.state',
            'sale_order_id.picking_ids.date_done',
            'sale_order_id.picking_ids.backorder_id',
            'account_id.monitor_prazo_nota', 'account_id.monitor_prazo_pacote',
            'account_id.monitor_prazo_entrega',
            'account_id.monitor_valor_especial',
            'account_id.monitor_especial_com_frete',
            'account_id.monitor_critico_espera',
            'account_id.monitor_prazo_backorder',
            'account_id.monitor_critico_backorder',
        ]
        if 'bonus_id' in self._fields:
            campos += ['bonus_id.state', 'bonus_id.arrived_date',
                       'bonus_id.picking_id.state',
                       'bonus_id.picking_id.date_done']
        return campos

    def _monitor_resumo_entrega(self):
        """As saídas da casa deste pedido, resumidas numa palavra."""
        self.ensure_one()
        saidas = self.sale_order_id.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing')
        # A bonificação não tem pedido de venda: o livro sai por uma BON/
        # pendurada na FICHA (liber_olist_bonus). Sem olhar para ela, 45
        # bonificações já despachadas abriram o prod como "críticas" — o caso
        # que o dono apontou foi o pedido 622, BON/2026/00117 validada em
        # setembro. O campo é de outro módulo, daí a pergunta antes de usar.
        ficha = self._monitor_ficha()
        if ficha and ficha.picking_id:
            saidas |= ficha.picking_id
        if not saidas:
            return False, False
        vivas = saidas.filtered(lambda p: p.state != 'cancel')
        if not vivas:
            return 'cancelada', False
        feitas = [p.date_done for p in vivas if p.date_done]
        abertas = vivas.filtered(lambda p: p.state != 'done')
        if abertas:
            # Backorder: a equipe validou o que havia e o resto ficou numa
            # saída nova pendurada na primeira (backorder_id). Sem isto o
            # pedido voltava a "Com nota, sem baixa", como se nada tivesse
            # saído.
            if feitas and any(p.backorder_id for p in abertas):
                return 'parcial', max(feitas).date()
            return 'aberta', False
        validada_em = max(feitas).date() if feitas else False
        return 'validada', validada_em

    @api.depends(lambda self: self._monitor_depends())
    def _compute_monitor(self):
        hoje = fields.Date.context_today(self)
        for pedido in self:
            conta = pedido.account_id
            entrega, validada_em = pedido._monitor_resumo_entrega()
            # A ficha de bonificação tem a sua própria confirmação — alguém
            # ligou e perguntou se o livro chegou. Vale mais que o silêncio
            # do Olist.
            situacao, entregue_em = pedido.situacao, pedido.data_entrega
            ficha = pedido._monitor_ficha()
            if ficha and ficha.state == 'arrived':
                situacao = 'Entregue'
                entregue_em = entregue_em or ficha.arrived_date
            elif ficha and ficha.state == 'lost':
                situacao = 'Não entregue'
            r = monitor_rules.classifica(
                situacao,
                pedido.xml_status in ('arquivado', 'sem_xml'),
                entrega, hoje,
                data_pedido=pedido.data_pedido,
                data_faturamento=pedido.data_faturamento,
                data_validacao=validada_em,
                data_entrega=entregue_em,
                prazo_nota=conta.monitor_prazo_nota,
                prazo_pacote=conta.monitor_prazo_pacote,
                prazo_entrega=conta.monitor_prazo_entrega,
                prazo_backorder=conta.monitor_prazo_backorder)
            pedido.monitor_etapa = r['etapa']
            pedido.monitor_desde = r['desde']
            pedido.monitor_dias = r['dias']
            pedido.monitor_atrasado = r['atrasado']
            pedido.monitor_em_andamento = (
                r['etapa'] in monitor_rules.EM_ANDAMENTO)
            base = pedido.valor or 0.0
            if not conta.monitor_especial_com_frete:
                base -= pedido.valor_frete or 0.0
            limite = conta.monitor_valor_especial
            especial = bool(limite) and base >= limite
            pedido.monitor_especial = especial
            espera = monitor_rules.dias_corridos(pedido.data_pedido, hoje)
            nivel, motivo = monitor_rules.gravidade(
                r['etapa'], r['atrasado'], r['dias'], espera,
                especial=especial,
                tem_rastreio=bool(pedido.codigo_rastreamento),
                bonificacao=pedido.e_bonificacao,
                prazo_entrega=conta.monitor_prazo_entrega,
                critico_espera=conta.monitor_critico_espera,
                critico_backorder=conta.monitor_critico_backorder)
            if pedido.monitor_baixa and nivel != monitor_rules.ENCERRADO:
                nivel = monitor_rules.ENCERRADO
                motivo = _("Baixa manual por %s",
                           pedido.monitor_baixa_por.name or _("alguém"))
                pedido.monitor_em_andamento = False
                pedido.monitor_atrasado = False
            pedido.monitor_gravidade = nivel
            pedido.monitor_cor = monitor_rules.cor(nivel)
            pedido.monitor_espera = espera
            pedido.monitor_motivo = motivo

    @api.model
    def cron_monitor_refresh(self):
        """Refaz dias e atraso dos pedidos em andamento.

        O compute guardado só roda quando um dado do pedido muda; o
        calendário anda sem avisar ninguém. Sem este cron, um pedido parado
        continuaria "há 1 dia" para sempre — exatamente o pedido que o
        acompanhamento existe para denunciar.
        """
        pedidos = self.search([('monitor_em_andamento', '=', True)])
        self.env.add_to_compute(self._fields['monitor_etapa'], pedidos)
        pedidos.flush_recordset()
        self._monitor_enfileira_releitura()
        return len(pedidos)

    # Não reler o mesmo pedido todo dia: o que o Olist não confirmou ontem
    # raramente confirma hoje, e cada leitura custa uma chamada da cota.
    RELER_A_CADA_DIAS = 3

    @api.model
    def _monitor_enfileira_releitura(self):
        """Põe na fila de leitura os pedidos cuja entrega o Odoo não conhece.

        O defeito que isto conserta (sondagem ao vivo, 12/12/2026): o detalhe
        do pedido — o único lugar em que o Olist informa data de envio e de
        entrega — era lido UMA vez, na chegada. Depois o espelho só seguia a
        situação pela listagem, que não traz datas. Resultado no prod: 229
        pedidos "Entregue" da N1-Site em novembro e nenhum com data; e pedido
        entregue depois de sete dias nem a situação nova recebia.

        Aqui só se marca a fila (`detalhe_pendente`); quem lê é o cron de
        detalhe do liber_olist, no ritmo da cota. Entram os pedidos recentes
        (janela da conta) que saíram ou constam como enviados/entregues e
        ainda não têm data de entrega.
        """
        hoje = fields.Date.context_today(self)
        lido_antes_de = fields.Datetime.now() - timedelta(
            days=self.RELER_A_CADA_DIAS)
        total = 0
        for conta in self.env['olist.account'].search([]):
            if conta.monitor_reler_dias <= 0:
                continue
            pedidos = self.search([
                ('account_id', '=', conta.id),
                ('detalhe_pendente', '=', False),
                ('data_entrega', '=', False),
                ('data_pedido', '>=',
                 hoje - timedelta(days=conta.monitor_reler_dias)),
                '|', ('detalhe_lido_em', '=', False),
                     ('detalhe_lido_em', '<', lido_antes_de),
                '|', ('monitor_etapa', '=', monitor_rules.SAIU),
                     ('situacao', 'in', ('Enviado', 'Entregue')),
            ])
            pedidos.write({'detalhe_pendente': True})
            total += len(pedidos)
        return total
