# -*- coding: utf-8 -*-

import logging
import re
from datetime import timedelta

import pytz

from odoo import _, api, fields, models, modules, tools
from odoo.exceptions import UserError, ValidationError

from . import olist_client

_logger = logging.getLogger(__name__)

# Fuso FIXO, nunca o do usuário: num cron o `tz` do usuário é vazio e cai em
# UTC calado - foi o que datou um pedido no dia seguinte e o fez sumir dos
# filtros do Olist (NOTES.md §6-quater).
OLIST_TZ = pytz.timezone('America/Sao_Paulo')

# Olist "situacao" codes. Use the code, never descricao_situacao: the
# description is Portuguese prose and will change; the code will not.
SIT_PENDENTE = '1'
SIT_CANCELADA = '3'
SIT_AUTORIZADA = '6'
SIT_EMITIDA_DANFE = '7'


class OlistAccount(models.Model):
    """One Olist/Tiny account, bound to one Odoo company.

    Deliberately one record per account rather than a single global setting:
    the group runs several companies, each with its own Olist account, and the
    binding company <-> token is what lets a note prove which company it belongs
    to instead of being filed under whoever ran the sync.
    """
    _name = 'olist.account'
    _description = "Conta Olist"
    _order = 'name'

    name = fields.Char(
        string="Nome", required=True,
        help="Rótulo livre, normalmente o nome do selo.")
    company_id = fields.Many2one(
        'res.company', string="Empresa", required=True,
        default=lambda self: self.env.company,
        help="A empresa do Odoo a que esta conta Olist pertence. Uma nota só é "
             "importada se o XML dela nomear o CNPJ desta empresa.")
    token = fields.Char(
        string="Token da API v2", required=True, groups='base.group_system',
        help="Olist ERP > Extensões > Token API. Dá acesso de ESCRITA à conta "
             "fiscal: trate como senha e troque se vazar.")
    active = fields.Boolean(string="Ativa", default=True)
    read_only = fields.Boolean(
        string="Somente leitura", default=True,
        help="Ligado, este módulo NUNCA escreve no Olist: lê o catálogo, lê os "
             "saldos, mostra a divergência — e para aí.\n"
             "É o que permite instalar num banco de ensaio (o `dev` é cópia do "
             "prod) com o token de VERDADE e conferir a comparação sem risco "
             "nenhum: não existe token de homologação no Olist, a conta é uma "
             "só. Desligar é a decisão de deixar a sincronia escrever.")
    create_missing_products = fields.Boolean(
        string="Criar produto que falta no Odoo", default=False,
        help="Desligado, o espelho do catálogo apenas CASA por ISBN e guarda o "
             "id interno do Olist; código que não existe no Odoo é contado e "
             "ignorado.\n"
             "Ligar isto faz o Olist criar produto no Odoo — o contrário do "
             "desenho, em que o Odoo é o razão e o Olist é o adaptador. Serve "
             "para semear um banco de ensaio vazio, não para uma base com "
             "catálogo de verdade: num ISBN que não casa por erro de dígito, o "
             "que nasce é um livro duplicado.")
    stock_reserve = fields.Integer(
        string="Margem de segurança (livros)", default=0,
        help="Quantos exemplares NUNCA são oferecidos ao Olist. O saldo enviado "
             "é o estoque do armazém MENOS esta margem, com piso em zero — "
             "abaixo dela o livro sai como esgotado em vez de ser vendido.\n"
             "Existe porque a contagem erra: entre a última conferência e a "
             "venda no marketplace há devolução no balcão, exemplar avariado e "
             "livro que saiu sem baixa. Vender o último exemplar de um número "
             "que talvez esteja errado é o que gera cancelamento de pedido.\n"
             "Por conta, e portanto por empresa: cada selo escolhe a sua.")
    last_sync = fields.Datetime("Notas lidas em", readonly=True, copy=False)
    last_stock_push = fields.Datetime("Estoque enviado em", readonly=True,
                                      copy=False)
    stock_push_cursor = fields.Integer(
        "Retomar o envio a partir de", readonly=True, copy=False, default=0,
        help="O id do último produto cujo estoque subiu. Existe porque a "
             "varredura não cabe num ciclo de cron: ela para onde o tempo "
             "acabou e a próxima rodada continua daqui, em vez de recomeçar "
             "do zero e nunca chegar ao fim. Zero = próxima rodada começa do "
             "início do catálogo.")
    stock_push_done = fields.Datetime(
        "Varredura completa em", readonly=True, copy=False,
        help="Quando o cron terminou de subir o catálogo inteiro desta conta. "
             "Existe porque o cron serve várias contas na mesma rodada: sem "
             "esta marca, a conta que terminava voltava ao começo na passada "
             "seguinte e tomava todo o tempo das outras (a N1-Site, em "
             "11/2026, recebia 14 livros em 48 h enquanto a EdLab Press "
             "subia sem parar).")
    stock_push_rodada = fields.Datetime(
        "Rodada já varrida", readonly=True, copy=False,
        help="O horário agendado (nextcall) da rodada do cron em que esta "
             "conta terminou a varredura. Enquanto for igual ao nextcall do "
             "cron, a conta está quite com a rodada e cede o tempo às outras. "
             "Uma execução manual adiantada conta para a rodada agendada "
             "seguinte.")
    # O placar da varredura. Um livro recusado pelo Olist NÃO levanta: o loop
    # segue, a varredura "termina", carimba `stock_push_done` e o cron sai
    # verde. Com o token vencido, todos os livros voltariam erro e nada no
    # Odoo diria isso fora do log do servidor. Os de "corrida" contam a
    # varredura em curso (que atravessa várias passadas); ao terminar, viram
    # os de "última", que é o que o vigia (`cron_vigiar_estoque`) lê.
    stock_push_ok_corrida = fields.Integer(readonly=True, copy=False)
    stock_push_erros_corrida = fields.Integer(readonly=True, copy=False)
    stock_push_ok_ultima = fields.Integer(
        "Livros enviados (última varredura)", readonly=True, copy=False)
    stock_push_erros_ultima = fields.Integer(
        "Livros com erro (última varredura)", readonly=True, copy=False)
    stock_push_erro_exemplo = fields.Char(
        "Último erro do envio", readonly=True, copy=False)
    stock_push_mudados_desde = fields.Datetime(
        "Movimentos enviados até", readonly=True, copy=False,
        help="O envio de hora em hora (só os livros que se movimentaram no "
             "Odoo) já subiu tudo o que mudou até este instante.")
    # O envio pedido pelo botão "Subir estoque agora", em segundo plano.
    stock_push_manual_pedido = fields.Datetime(
        "Envio pela tela pedido em", readonly=True, copy=False)
    stock_push_manual_fim = fields.Datetime(
        "Último envio pela tela terminou em", readonly=True, copy=False)
    stock_push_manual_total = fields.Integer(readonly=True, copy=False)
    stock_push_manual_feitos = fields.Integer(readonly=True, copy=False)
    stock_push_manual_erros = fields.Integer(readonly=True, copy=False)
    stock_push_manual_cursor = fields.Integer(readonly=True, copy=False)
    stock_alerta = fields.Char(
        "Alerta de estoque em aberto", readonly=True, copy=False,
        help="O problema que o vigia do estoque já avisou no canal "
             "#Administrators. Guardado para avisar UMA vez por problema "
             "(um canal que repete a mesma notícia a cada três horas é um "
             "canal que ninguém lê) e para avisar quando ele se resolve.")
    last_catalogue_pull = fields.Datetime("Catálogo lido em", readonly=True,
                                          copy=False)
    last_stock_pull = fields.Datetime("Saldos lidos em", readonly=True,
                                      copy=False)
    last_orders_pull = fields.Datetime("Pedidos lidos em", readonly=True,
                                       copy=False)
    order_stock_cutoff = fields.Date(
        string="Operar pedidos a partir de (aposentado)",
        help="APOSENTADO em 22/08/2026: o corte e o Consolidar histórico "
             "eram andaime da migração e saíram do produto — importar sempre "
             "registra por inteiro. O campo só existe até a limpeza final, "
             "porque views antigas no banco o citam até o -u passar.")
    payment_journal_id = fields.Many2one(
        'account.journal', string="Diário do recebimento",
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help="Onde o valor da venda de marketplace é lançado como recebido. O "
             "comprador já pagou ao Olist quando o pedido chega aqui: deixar o "
             "título em aberto faria o financeiro cobrar quem já pagou.\n"
             "Use um diário PRÓPRIO do marketplace, não a conta bancária: o "
             "dinheiro está com o Olist até o repasse cair no banco, e é a "
             "reconciliação desse diário contra o repasse que revela as taxas.\n"
             "O diário precisa liquidar na PRÓPRIA conta (a conta de "
             "transitória do método de pagamento igual à conta padrão do "
             "diário): é o que faz a fatura nascer Paga em vez de ficar "
             "\"Em pagamento\" para sempre.\n"
             "Vazio: nada é lançado, e a fatura fica em aberto.")
    invoice_auto_post = fields.Boolean(
        string="Lançar a fatura ao criar", default=True,
        help="A nota JÁ foi autorizada pela SEFAZ quando chega aqui — a fatura "
             "não emite nada, ela registra um fato fiscal consumado. Por isso "
             "nasce lançada.\n"
             "Desligue para conferir antes: a fatura fica em rascunho e alguém "
             "lança à mão.")
    marketplace_picking_type_id = fields.Many2one(
        'stock.picking.type', string="Caixa de despacho", readonly=True,
        copy=False,
        help="O tipo de operação das entregas de marketplace (série MP/OUT/). "
             "Nasce sozinho no primeiro pedido importado: o pacote de pessoa "
             "física é outro trabalho — pequeno, um livro, a etiqueta do "
             "Olist — e misturado ao WH/OUT genérico (o palete da Amazon, a "
             "remessa da livraria) ele some. A caixa própria vira um cartão "
             "no Inventário: a fila de embalagem, sem precisar de filtro.")

    order_ids = fields.One2many('olist.order', 'account_id',
                                string="Espelho de pedidos")
    order_count = fields.Integer("Pedidos", compute='_compute_order_count')
    order_detail_coverage = fields.Char(
        "Cobertura do detalhe", compute='_compute_order_count',
        help="Quantos pedidos já tiveram o DETALHE lido — e é o detalhe que "
             "traz os itens. Enquanto não for 100%, a coluna 'Vendido' da tela "
             "de catálogo é um piso, não o total: um livro pode aparecer com "
             "zero apenas porque os pedidos dele ainda não foram abertos.")
    order_pending_count = fields.Integer(
        "Pedidos a importar", compute='_compute_order_count',
        help="Pedidos com detalhe lido, não cancelados e DENTRO do corte, que "
             "ainda não entraram no Odoo. Os anteriores ao corte não contam: "
             "são história para consolidação, não fila de trabalho.")
    channel_ids = fields.One2many('olist.channel', 'account_id',
                                  string="Canais do Olist")
    channel_count = fields.Integer("Canais", compute='_compute_channel_count')
    channel_unmapped_count = fields.Integer(
        "Canais sem mapear", compute='_compute_channel_count',
        help="Canais que o Olist já usou e que ainda não têm canal de venda "
             "da casa. Pedido que chega por eles entra sem canal.")
    panel_ids = fields.One2many('nfe.xml.panel', 'olist_account_id',
                                string="NFes importadas")
    panel_count = fields.Integer("NFes", compute='_compute_panel_count')
    mirror_ids = fields.One2many('olist.product', 'account_id',
                                 string="Espelho do catálogo")
    mirror_count = fields.Integer("Linhas do espelho",
                                  compute='_compute_mirror_count')
    diverge_count = fields.Integer(
        "Divergentes", compute='_compute_mirror_count',
        help="Linhas em que o Olist oferece número diferente do nosso.")

    @api.constrains('company_id', 'active')
    def _check_one_active_account_per_company(self):
        """One active account per company - the binding must be unambiguous.

        Every entry point resolves the account BY COMPANY and takes the first
        hit; with two, which Olist account a company writes to would depend on
        record order. Archived accounts are exempt: keeping an old token on file
        is fine, it just cannot be a candidate.
        """
        for account in self:
            if not account.active:
                continue
            if self.search_count([('company_id', '=', account.company_id.id),
                                  ('id', '!=', account.id)]):
                raise ValidationError(_(
                    "A empresa %s já tem uma conta Olist ativa. Arquive a "
                    "antiga em vez de manter duas: é a empresa que decide em "
                    "qual conta se escreve, então ela precisa apontar para uma "
                    "só.",
                    account.company_id.display_name))

    @api.constrains('payment_journal_id')
    def _check_payment_journal_settles_on_its_own_account(self):
        """O diário do marketplace tem de liquidar na própria conta.

        Com uma conta transitória ("Outstanding Receipts") diferente da conta
        padrão do diário, o núcleo do Odoo considera o recebimento NÃO
        conferido enquanto ninguém o casar com um extrato bancário — e o
        extrato nunca vem, porque o dinheiro está com o Olist e não no banco.
        A fatura então fica "Em pagamento" para sempre, e o financeiro passa a
        cobrar quem já pagou: foi exatamente a queixa de 11/09/2026.

        Quando a conta transitória É a conta padrão do diário (e ela é de tipo
        caixa), o núcleo trata o recebimento como conferido na hora
        (`_compute_reconciliation_status`: "Allow user managing payments
        without any statement lines by using the bank account directly") e a
        fatura nasce Paga. O saldo continua parado na conta do gateway até o
        repasse cair — que é o que se queria desde o começo.

        Não corrigimos o diário sozinhos de propósito: ele pode ser
        compartilhado, e mexer na conta transitória de um diário bancário de
        verdade quebraria a conciliação dele. Quem escolhe o diário arruma o
        diário.
        """
        for account in self:
            diario = account.payment_journal_id
            if not diario:
                continue
            padrao = diario.default_account_id
            if not padrao:
                raise ValidationError(_(
                    "O diário %s não tem conta padrão. Sem ela o recebimento "
                    "do marketplace não tem onde pousar: defina a conta do "
                    "gateway no diário antes de escolhê-lo aqui.",
                    diario.display_name))
            # `browse` de um id falso devolve um registro vazio: filtrar aqui
            # deixa o caso "sem conta transitória" com mensagem própria, em vez
            # de sair como "liquida em , ".
            transitorias = (diario._get_journal_inbound_outstanding_payment_accounts()
                            .filtered(lambda a: a.id))
            if not transitorias:
                raise ValidationError(_(
                    "O diário %(diario)s não tem conta de destino nos "
                    "pagamentos recebidos. O Odoo recusa lançar o recebimento "
                    "sem ela, e a fatura do marketplace ficaria em aberto.\n\n"
                    "Conserto: em Contabilidade > Configuração > Diários, abra "
                    "%(diario)s, aba Pagamentos recebidos, e ponha "
                    "%(padrao)s como conta de destino.",
                    diario=diario.display_name, padrao=padrao.display_name))
            fora = transitorias - padrao
            if fora:
                raise ValidationError(_(
                    "O diário %(diario)s liquida em %(fora)s, e não na sua "
                    "própria conta %(padrao)s.\n\n"
                    "Assim a fatura do marketplace fica \"Em pagamento\" para "
                    "sempre: o Odoo espera um extrato bancário para conferir o "
                    "recebimento, e extrato não virá — o dinheiro está com o "
                    "Olist até o repasse.\n\n"
                    "Conserto: em Contabilidade > Configuração > Diários, abra "
                    "%(diario)s, aba Pagamentos recebidos, e ponha "
                    "%(padrao)s como conta de destino.",
                    diario=diario.display_name,
                    fora=", ".join(fora.mapped('display_name')),
                    padrao=padrao.display_name))

    def _banco_neutralizado(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'database.is_neutralized') in ('true', 'True', '1')

    def write(self, vals):
        """Num banco NEUTRALIZADO o somente-leitura não se desliga. Nunca.

        Regra do dono (22/08/2026): staging sempre em leitura. A descida já
        liga o read_only, mas trava de descida vale só no momento da descida
        — um clique de teste no toggle, dias depois, rearma a escrita numa
        conta fiscal VIVA, porque não existe token de homologação no Olist.
        O carimbo `database.is_neutralized` (que toda descida grava) é o que
        diz "isto é um clone": clone lê, compara, e não escreve.
        """
        if vals.get('read_only') is False and self._banco_neutralizado():
            raise UserError(_(
                "Este banco é um CLONE neutralizado (staging/ensaio): o "
                "somente-leitura do Olist não se desliga aqui. O token é o "
                "da conta fiscal viva — escrever a partir de um clone é "
                "escrever na loja de verdade. Sincronizar é ato do prod."))
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        """A caixa de despacho nasce JUNTO com a conta, não no primeiro uso.

        O nascimento preguiçoso enganou na primeira olhada: o depósito abriu o
        Inventário procurando o cartão Marketplaces e ele não existia porque
        nenhum pedido tinha sido importado ainda. Cartão que só aparece depois
        do primeiro pacote é cartão que ninguém encontra na hora de procurar.
        """
        if self._banco_neutralizado():
            # Conta criada DENTRO de um clone nasce lendo, decida o que
            # decidir quem a criou — mesma trava do write, no outro portão.
            for vals in vals_list:
                vals['read_only'] = True
        contas = super().create(vals_list)
        for conta in contas:
            conta._marketplace_picking_type()
        return contas

    def _marketplace_picking_type(self):
        """A caixa de despacho do marketplace — get-or-create, no primeiro uso.

        Tudo em sudo(), pela lição do liber_soc_moves: criar o tipo já era
        sudo, mas gravar o resultado na conta não — e o primeiro usuário
        não-administrador a importar um pedido levava AccessError. Não há
        escalada: o valor gravado é o registro que o método acabou de criar.
        """
        self.ensure_one()
        if self.marketplace_picking_type_id:
            return self.marketplace_picking_type_id
        warehouse = self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', self.company_id.id)], limit=1)
        if not warehouse:
            return False
        seq = self.env['ir.sequence'].sudo().create({
            'name': "Marketplaces (%s)" % self.company_id.name,
            'prefix': 'MP/OUT/%(year)s/',
            'padding': 5,
            'company_id': self.company_id.id,
        })
        tipo = self.env['stock.picking.type'].sudo().create({
            'name': "Marketplaces",
            'code': 'outgoing',
            'sequence_id': seq.id,
            'sequence_code': 'MP/OUT',
            'warehouse_id': warehouse.id,
            'company_id': self.company_id.id,
            'default_location_src_id': warehouse.lot_stock_id.id,
            'default_location_dest_id':
                self.env.ref('stock.stock_location_customers').id,
        })
        self.sudo().marketplace_picking_type_id = tipo
        return tipo

    @api.depends('channel_ids.team_id')
    def _compute_channel_count(self):
        for account in self:
            account.channel_count = len(account.channel_ids)
            account.channel_unmapped_count = len(
                account.channel_ids.filtered(lambda c: not c.team_id))

    @api.depends('panel_ids')
    def _compute_panel_count(self):
        for account in self:
            account.panel_count = len(account.panel_ids)

    @api.depends('mirror_ids.state')
    def _compute_mirror_count(self):
        for account in self:
            account.mirror_count = len(account.mirror_ids)
            account.diverge_count = len(account.mirror_ids.filtered(
                lambda l: l.state in ('olist_maior', 'olist_menor')))

    def action_view_panels(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("NFes de %s", self.name),
            'res_model': 'nfe.xml.panel',
            'view_mode': 'list,form',
            'domain': [('olist_account_id', '=', self.id)],
        }

    # ------------------------------------------------------------------
    # Sync
    # ------------------------------------------------------------------
    def action_sync(self):
        """Pull every nota of the account into nfe.xml.panel. Read-only on Olist."""
        for account in self:
            account._sync_notas()
        return True

    @api.model
    def cron_sync(self):
        for account in self.search([]):
            try:
                account._sync_notas()
            except Exception as exc:  # one bad account must not stop the others
                _logger.exception("Olist sync failed for %s: %s", account.name, exc)

    def _sync_notas(self):
        self.ensure_one()
        token = self.sudo().token
        if not token:
            raise UserError(_("A conta Olist %s não tem token da API.",
                              self.name))

        Panel = self.env['nfe.xml.panel'].sudo()
        company_cnpj = re.sub(r'\D', '', self.company_id.partner_id.vat or '')
        if not company_cnpj:
            raise UserError(_(
                "A empresa %s não tem CNPJ. Sem ele não há como provar que uma "
                "nota é dela.", self.company_id.name))

        imported = cancelled = skipped = adopted = 0
        for nota in olist_client.list_notas(token):
            key = nota.get('chave_acesso')
            # No access key means SEFAZ never authorised it (pending, or
            # cancelled before authorisation): there is no XML to fetch and
            # nothing to book.
            if not key:
                continue

            existing = Panel.search([('key', '=', key)], limit=1)

            # A note authorised and LATER cancelled still has a key and an XML,
            # and would otherwise be booked as a good sale: the cancellation
            # lives in a separate event document, never inside the note's XML.
            if nota.get('situacao') == SIT_CANCELADA:
                if existing and not existing.is_cancelled:
                    self._flag_cancelled(existing, nota)
                    cancelled += 1
                continue

            if existing:
                # ADOÇÃO: o painel veio por outro caminho (o legado, um upload)
                # e não sabe que é desta nota do Olist. Sem o carimbo, o pedido
                # do espelho nunca acha o próprio XML — foram 843 assim no prod
                # em 19/08/2026, e é o que trava a consolidação do histórico.
                # Carimbar não muda o documento: só o apresenta ao pedido.
                if not existing.olist_nota_id:
                    existing.write({'olist_nota_id': str(nota['id']),
                                    'olist_account_id': self.id})
                    adopted += 1
                skipped += 1
                continue

            xml = olist_client.get_nota_xml(token, nota['id'])
            if not xml:
                _logger.warning("Olist nota %s: no XML after retries", nota['id'])
                continue

            # The XML must name THIS company. Anything else means the token and
            # the company were mismatched in the configuration - importing it
            # would file real fiscal documents under the wrong company.
            company = Panel._company_from_xml(xml)
            if company != self.company_id:
                _logger.error(
                    "Olist nota %s (key %s) belongs to %s, not to %s - skipped.",
                    nota['id'], key,
                    company.name or _("no known company"), self.company_id.name)
                continue

            panel = Panel._ingest_xml(
                xml, "olist-%s.xml" % nota['id'], company=company, source='olist',
                extra_vals={
                    'olist_account_id': self.id,
                    'olist_nota_id': str(nota['id']),
                })
            if panel:
                imported += 1

        # A nota que acabou de chegar pode ser a que um despacho sem nota
        # esperava (política 'com ou sem nota' das Definições): a fatura se
        # completa agora, não numa madrugada futura.
        completadas = self.env['olist.order']._completar_faturas_pendentes(
            account=self)

        self._carimba_relogio('last_sync')
        _logger.info("Olist %s: %s imported, %s cancelled, %s already known "
                     "(%s adopted), %s invoices completed.",
                     self.name, imported, cancelled, skipped, adopted,
                     completadas)
        return {'imported': imported, 'cancelled': cancelled,
                'skipped': skipped, 'adopted': adopted,
                'completadas': completadas}


    #: Os carimbos de relógio da ficha da conta. São informativos: dizem
    #: "quando isto rodou pela última vez" e nada mais depende deles.
    CARIMBOS = ('last_sync', 'last_orders_pull', 'last_catalogue_pull',
                'last_stock_pull', 'last_stock_push')

    def _carimba_relogio(self, campo, quando=None):
        """Grava um carimbo de "rodou em" FORA da transação da rodada.

        Todas as rotinas desta classe escrevem na MESMA linha de
        `olist_account`, e o push de estoque a reescreve a cada livro -- de
        dois em dois segundos, durante a varredura inteira, em laço contínuo
        enquanto tem fila. Quem grava o próprio carimbo no fim de uma
        transação longa colide, e o Postgres recusa com `could not serialize
        access due to concurrent update`. A rodada inteira morre por causa de
        um campo que só serve para mostrar uma data na tela.

        Aconteceu duas vezes em uma semana, e a segunda é a lição: em 08/09
        consertei o `last_sync` e só ele; em 10/09 o mesmo erro voltou pelo
        `last_orders_pull`. Era defeito de CLASSE, não de campo -- por isso
        agora todos os cinco carimbos passam por aqui.

        A gravação vai para um cursor PRÓPRIO, que abre, escreve e fecha na
        hora: a linha fica presa por milissegundos em vez de meio minuto. Se
        ainda assim colidir, o preço é uma data desatualizada, nunca a rodada.

        **Não use em rotina que já é dona da linha.** O push de estoque
        reescreve o `stock_push_cursor` do começo ao fim da própria rodada:
        para ele, um cursor à parte commita no meio do voo e derruba a
        transação que o chamou. Lá o carimbo vai direto, e o comentário no
        lugar diz por quê. Aqui serve a quem toca a linha UMA vez, no fim.

        Em teste escreve direto: cursor novo não enxerga a transação do teste,
        e o registro nem existiria lá.
        """
        self.ensure_one()
        if campo not in self.CARIMBOS:
            raise ValueError("carimbo desconhecido: %s" % campo)
        quando = quando or fields.Datetime.now()
        if tools.config['test_enable'] or modules.module.current_test:
            self.sudo().write({campo: quando})
            return True
        try:
            with self.pool.cursor() as cr:
                self.with_env(self.env(cr=cr)).sudo().write({campo: quando})
        except Exception as exc:  # noqa: BLE001 - carimbo não derruba rodada
            _logger.warning("Olist %s: não deu para carimbar %s (%s).",
                            self.name, campo, exc)
        return True

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------
    def action_import_products(self):
        """Mirror the Olist catalogue into product.product, keyed by ISBN.

        Olist's product `codigo` is the ISBN-13, which for a book IS its EAN-13,
        so it lands straight in `barcode`: the book's own identity is the join
        key, and there is no mapping table to drift out of sync. Existing
        products are matched and left alone (their price and name are ours).

        By default nothing is CREATED here - see `create_missing_products`. On
        a real catalogue the mirror is a mapping job, not an import: what comes
        back from Olist is an id to remember, and an unmatched ISBN is news to
        look at, not a product to invent.
        """
        self.ensure_one()
        # Pinned to this account's company: the internal id captured below is a
        # company-dependent value, and writing it outside the right company
        # would file this account's ids under whoever happened to run the
        # import.
        Product = self.env['product.product'].with_context(
            allowed_company_ids=[self.company_id.id])
        created = matched = skipped = missing = 0
        for prod in olist_client.list_produtos(self.sudo().token):
            code = (prod.get('codigo') or '').strip()
            if not code:
                skipped += 1
                continue
            # Olist's internal id: not our join key (the ISBN is), but the ONLY
            # key the stock endpoint accepts. Captured here, where we already
            # hold both, so the stock push never has to search for it later.
            olist_id = str(prod['id']) if prod.get('id') else False
            existing = Product.search([('barcode', '=', code)], limit=1)
            if existing:
                # Left otherwise alone (name and price are ours), but backfill
                # the Olist id if we did not have it yet.
                if olist_id and existing.olist_produto_id != olist_id:
                    existing.olist_produto_id = olist_id
                matched += 1
                continue
            if not self.create_missing_products:
                # O caminho normal numa base com catálogo de verdade: o Odoo é
                # o razão, e um ISBN que não casa é notícia (dígito errado,
                # livro de outro selo, produto arquivado) - não motivo para
                # inventar produto.
                missing += 1
                continue
            Product.create({
                'name': prod.get('nome') or code,
                'barcode': code,
                'default_code': code,
                'list_price': float(prod.get('preco') or 0.0),
                'type': 'consu',
                'is_storable': True,
                'olist_produto_id': olist_id,
            })
            created += 1
        _logger.info("Olist %s: %s products created, %s already known, %s sem "
                     "correspondência no Odoo, %s without a code.",
                     self.name, created, matched, missing, skipped)
        return {'created': created, 'matched': matched, 'missing': missing,
                'skipped': skipped}

    # ------------------------------------------------------------------
    # Stock push (bulk + cron) - the write-back the products model performs
    # ------------------------------------------------------------------
    def action_push_stock(self):
        """Botão "Subir estoque agora": PEDE o envio e volta na hora.

        Antes ele subia o catálogo inteiro dentro do clique - ~450 livros a
        ~2,2 s, a tela presa por quinze minutos, e quem desistia e clicava de
        novo punha dois envios disputando a cota da API (14/12/2026: "API
        Bloqueada - Excedido o número de acessos"). Agora o clique marca o
        pedido e acorda um cron; o progresso aparece na ficha da conta.
        """
        self.ensure_one()
        self._check_writable()
        if self.stock_push_manual_pedido:
            msg, tipo = _("Já há um envio em andamento: %(f)s de %(t)s "
                          "livros.", f=self.stock_push_manual_feitos,
                          t=self.stock_push_manual_total), 'warning'
        else:
            self.write({
                'stock_push_manual_pedido': fields.Datetime.now(),
                'stock_push_manual_fim': False,
                'stock_push_manual_total': len(self._stock_push_products()),
                'stock_push_manual_feitos': 0,
                'stock_push_manual_erros': 0,
                'stock_push_manual_cursor': 0,
            })
            self.env.ref('liber_olist.cron_olist_push_stock_manual'
                         ).sudo()._trigger()
            msg, tipo = _("Envio iniciado em segundo plano: %(t)s livros. "
                          "O progresso aparece nesta ficha; recarregue a "
                          "página para atualizar.",
                          t=self.stock_push_manual_total), 'success'
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _("Olist: estoque"), 'message': msg,
                       'type': tipo,
                       'next': {'type': 'ir.actions.client',
                                'tag': 'soft_reload'}},
        }

    @api.model
    def cron_push_stock_manual(self):
        """Executa os envios pedidos pelo botão, retomando de onde parou."""
        contas = self.search([('stock_push_manual_pedido', '!=', False)])
        for conta in contas:
            try:
                conta._push_manual()
            except Exception as exc:  # noqa: BLE001
                _logger.exception("Olist: envio pedido na tela falhou em "
                                  "%s: %s", conta.name, exc)
        pendente = sum(
            c.stock_push_manual_total - c.stock_push_manual_feitos
            for c in contas if c.stock_push_manual_pedido)
        self._grava_ja(0, restantes=max(pendente, 0))

    def _push_manual(self):
        self.ensure_one()
        self._check_writable()
        restante = self._grava_ja()
        cursor = self.stock_push_manual_cursor
        products = self._stock_push_products().filtered(
            lambda p: p.id > cursor)
        restante = self._grava_ja(0, restantes=len(products))
        parou = False
        for feitos, product in enumerate(products):
            if restante < 6:
                parou = True
                break
            try:
                status, detail = product._push_stock_to_olist(self)
            except Exception as exc:  # noqa: BLE001
                status, detail = 'ERR', str(exc)
            vals = {'stock_push_manual_cursor': product.id,
                    'stock_push_manual_feitos':
                        self.stock_push_manual_feitos + 1}
            if status != 'OK':
                vals['stock_push_manual_erros'] = \
                    self.stock_push_manual_erros + 1
                vals['stock_push_erro_exemplo'] = ("%s: %s" % (
                    product.default_code or product.display_name,
                    detail))[:500]
            self.write(vals)
            restante = self._grava_ja(1, restantes=len(products) - feitos - 1)
        if not parou:
            agora = fields.Datetime.now()
            self.write({'stock_push_manual_pedido': False,
                        'stock_push_manual_fim': agora,
                        'last_stock_push': agora})

    @api.model
    def cron_push_stock(self):
        """Nightly: push on-hand to Olist for every account. active=False by
        default (see data/olist_cron.xml) - a stock write path is armed by hand,
        never on install."""
        accounts = self.search([])
        falharam = self.browse()
        for account in accounts:
            try:
                account._push_all_stock(interactive=False)
            except Exception as exc:  # one account must not stop the others
                falharam |= account
                _logger.exception("Olist stock push failed for %s: %s",
                                  account.name, exc)
        # O que falta é a SOMA das contas, dito por último. Cada conta declara
        # só a própria fila durante a varredura; a palavra final era de quem
        # rodou por último, e uma conta que terminava dizia "remaining 0" pela
        # rodada inteira. Só-leitura e conta que falhou não entram: nenhuma das
        # duas vai subir nada nesta rodada, e contá-las deixaria o job
        # re-executando para sempre (o erro fica no log, a cada noite).
        pendente = sum(a._stock_push_pendente()
                       for a in accounts - falharam if not a.read_only)
        self._grava_ja(0, restantes=pendente)

    @api.model
    def cron_push_stock_mudados(self):
        """De hora em hora: sobe só os livros que se movimentaram no Odoo.

        A varredura noturna é a rede: ela acerta o catálogo inteiro uma vez
        por dia. Mas entre uma noite e outra o Odoo vende direto, consigna e
        bonifica - em 14/12/2026 foram ~380 exemplares saindo da prateleira
        entre 9h e 12h - e o Olist seguia oferecendo esses livros até a noite
        seguinte. Este cron fecha esse buraco com poucas chamadas (dezenas por
        dia, não as ~670 da varredura).

        Desarmado ao nascer, como o push noturno: é ESCRITA numa conta fiscal
        viva. E não roda enquanto a varredura noturna estiver no meio
        (cursor > 0): as duas disputariam a linha da conta (NOTES §20), e a
        varredura já vai subir esses livros de qualquer jeito.
        """
        contas = self.search([('read_only', '=', False)])
        if any(c.stock_push_manual_pedido for c in contas):
            # O envio pedido na tela já sobe o catálogo inteiro; dois envios
            # juntos estouram a cota da API (14/12/2026).
            _logger.info("Olist: envio pela tela em curso, envio dos "
                         "mudados fica para a próxima hora.")
            return
        if any(c.stock_push_cursor for c in contas):
            _logger.info("Olist: varredura noturna em curso, envio dos "
                         "mudados fica para a próxima hora.")
            return
        for conta in contas:
            try:
                conta._push_mudados()
            except Exception as exc:  # uma conta não para as outras
                _logger.exception("Olist: envio dos mudados falhou em %s: %s",
                                  conta.name, exc)

    def _stock_push_mudados_products(self, desde):
        """Os livros desta conta com movimento concluído depois de `desde`."""
        self.ensure_one()
        moves = self.env['stock.move'].sudo().search([
            ('state', '=', 'done'), ('date', '>', desde),
            ('company_id', '=', self.company_id.id)])
        tmpl_ids = set(moves.product_id.product_tmpl_id.ids)
        return self._stock_push_products().filtered(
            lambda p: p.id in tmpl_ids)

    def _push_mudados(self):
        self.ensure_one()
        self._check_writable()
        inicio = fields.Datetime.now()
        desde = (self.stock_push_mudados_desde or self.stock_push_done
                 or inicio - timedelta(days=1))
        products = self._stock_push_mudados_products(desde)
        restante = self._grava_ja(0, restantes=len(products))
        ok, erros, parou = 0, 0, False
        for feitos, product in enumerate(products):
            if restante < 6:
                parou = True
                break
            try:
                status, _detail = product._push_stock_to_olist(self)
            except Exception:  # noqa: BLE001 - um livro não para os outros
                status = 'ERR'
            if status == 'OK':
                ok += 1
            else:
                erros += 1
            restante = self._grava_ja(1, restantes=len(products) - feitos - 1)
        if not parou:
            # Só avança a marca quando subiu tudo: se o tempo acabou, a
            # próxima hora refaz a lista inteira. tipo=B é balanço absoluto,
            # então reenviar o mesmo livro é inofensivo.
            self.stock_push_mudados_desde = inicio
        _logger.info("Olist %s: %s livro(s) movimentado(s) desde %s, %s "
                     "enviado(s), %s com erro%s.", self.name, len(products),
                     desde, ok, erros, " (parou por tempo)" if parou else "")
        return {'ok': ok, 'errors': erros, 'parou': parou}

    def _stock_push_products(self):
        """Os livros que esta conta sobe: os que existem no Olist, aqui."""
        self.ensure_one()
        return self.env['product.template']._in_olist_company(
            self.company_id).search(
            [('olist_produto_id', '!=', False),
             ('company_id', 'in', [False, self.company_id.id])], order='id')

    def _varreu_nesta_rodada(self):
        """A conta já subiu o catálogo inteiro na rodada do cron em curso?

        A rodada se reconhece pelo `nextcall` do cron: ele só anda quando o job
        termina de vez, e fica parado por mais que o job se re-execute — era o
        que se via no prod, 18/11 02:00 ainda pendente às 18h. Quem terminou
        guarda esse valor; igual ao de agora, está quite com a rodada.

        Não pelo `lastcall`, que parece servir e não serve: o executor o grava
        com o relógio da transação do cron, que é o INÍCIO da última execução.
        A conta que terminasse nessa execução ficaria com a marca depois dele,
        e na noite seguinte seria dada como já varrida.

        Fora de um cron (sem `cron_id` no contexto) nada está varrido.
        """
        self.ensure_one()
        cron_id = self.env.context.get('cron_id')
        if not cron_id or not self.stock_push_rodada:
            return False
        nextcall = self.env['ir.cron'].sudo().browse(cron_id).nextcall
        return self.stock_push_rodada == nextcall

    def _stock_push_pendente(self):
        """Quantos livros ainda faltam subir nesta rodada."""
        self.ensure_one()
        if self._varreu_nesta_rodada():
            return 0
        return len(self._stock_push_products().filtered(
            lambda p: p.id > self.stock_push_cursor))

    # ------------------------------------------------------------------
    # O vigia do estoque
    # ------------------------------------------------------------------
    # O alerta de cron do edlab_stack só fala quando o job LEVANTA. Os três
    # incidentes do push foram outra coisa: em 08/2026 ele estourava o tempo
    # (esse o alerta pegaria), mas em 11/2026 a N1-Site passou dias recebendo
    # 14 livros em 48 h com o cron verde, e um token vencido faria cada livro
    # voltar erro sem que nada levantasse. O sintoma comum é um só: o Olist
    # deixa de receber o estoque inteiro. É isso que o vigia mede, pelo
    # resultado e não pela execução.

    # Uma rodada por noite; 36 h dão uma noite de folga antes de avisar.
    VIGIA_HORAS = 36
    # Erro em uns poucos livros é dado do item (ISBN que sumiu do Olist). Em
    # um quinto do catálogo já é a integração.
    VIGIA_ERROS_MIN = 5
    VIGIA_ERROS_FRACAO = 0.2

    def _quando(self, dt):
        if not dt:
            return _("nunca")
        return pytz.utc.localize(dt).astimezone(
            pytz.timezone('America/Sao_Paulo')).strftime('%d/%m %H:%M')

    def _diagnostico_estoque(self, agora=None):
        """O problema do estoque desta conta, ou None. Só lê.

        Devolve (chave, nível, texto). A chave identifica o PROBLEMA, não o
        texto: o vigia avisa quando ela muda, e o texto traz números que mudam
        a cada rodada sem que a notícia mude.
        """
        self.ensure_one()
        if self.read_only:
            return None
        agora = agora or fields.Datetime.now()
        cron = self.env.ref('liber_olist.cron_olist_push_stock',
                            raise_if_not_found=False)
        if not cron or not cron.sudo().active:
            return ('desarmado', 'danger', _(
                "A ação agendada \"Olist: subir estoque (balanço)\" está "
                "desativada, e a conta %(conta)s não está em somente-leitura: "
                "o estoque não sobe para o Olist. Última varredura completa: "
                "%(done)s.",
                conta=self.name, done=self._quando(self.stock_push_done)))
        cron = cron.sudo()
        referencia = self.stock_push_done or self.create_date
        if referencia and agora - referencia > timedelta(
                hours=self.VIGIA_HORAS):
            falta = len(self._stock_push_products().filtered(
                lambda p: p.id > self.stock_push_cursor))
            return ('atrasado', 'danger', _(
                "%(conta)s: o Olist não recebe o estoque completo desde "
                "%(done)s (último envio parcial: %(push)s). Faltam %(falta)s "
                "livro(s) nesta varredura. Cron: próxima execução %(next)s, "
                "%(fail)s falha(s) seguidas.",
                conta=self.name, done=self._quando(self.stock_push_done),
                push=self._quando(self.last_stock_push), falta=falta,
                next=self._quando(cron.nextcall),
                fail=cron.failure_count or 0))
        erros, ok = self.stock_push_erros_ultima, self.stock_push_ok_ultima
        if erros >= self.VIGIA_ERROS_MIN and \
                erros >= (erros + ok) * self.VIGIA_ERROS_FRACAO:
            return ('erros', 'warning', _(
                "%(conta)s: a última varredura (%(done)s) terminou com "
                "%(erros)s de %(total)s livro(s) recusados pelo Olist. "
                "Exemplo: %(ex)s",
                conta=self.name, done=self._quando(self.stock_push_done),
                erros=erros, total=erros + ok,
                ex=self.stock_push_erro_exemplo or "-"))
        return None

    @api.model
    def cron_vigiar_estoque(self):
        """Avisa no #Administrators quando o Olist deixa de receber estoque.

        Uma vez por problema, e de novo quando ele se resolve. Só lê: nunca
        religa cron nem reenvia nada — consertar é ato de gente.
        """
        Alert = self.env['capela.alert'].sudo() \
            if 'capela.alert' in self.env else None
        for conta in self.search([]):
            achado = conta._diagnostico_estoque()
            chave = achado and achado[0] or False
            if chave == (conta.stock_alerta or False):
                continue
            if achado:
                titulo, nivel, texto = (_("Olist: estoque desatualizado"),
                                        achado[1], achado[2])
            else:
                titulo, nivel, texto = (
                    _("Olist: estoque normalizado"), 'info',
                    _("%(conta)s: varredura completa em %(done)s, %(ok)s "
                      "livro(s) enviados, %(erros)s com erro.",
                      conta=conta.name,
                      done=conta._quando(conta.stock_push_done),
                      ok=conta.stock_push_ok_ultima,
                      erros=conta.stock_push_erros_ultima))
            _logger.warning("%s - %s", titulo, texto)
            if Alert is not None:
                Alert._post(titulo, texto, level=nivel)
            conta.stock_alerta = chave

    # ------------------------------------------------------------------
    # Espelho do catálogo (leitura) - o que alimenta a tela de comparação
    # ------------------------------------------------------------------
    def action_pull_catalogue(self):
        """Traz o catálogo do Olist para o espelho. Leitura, e barata.

        Seis chamadas (uma por página), não uma por livro: `produtos.pesquisa`
        não devolve saldo, então esta etapa monta as linhas e o saldo entra
        depois - pela janela incremental do cron, ou pelo botão de ler o saldo
        das linhas escolhidas. Separar as duas coisas é o que torna o espelho
        possível de manter sem gastar vinte minutos de cota por atualização.
        """
        self.ensure_one()
        Mirror = self.env['olist.product']
        existentes = {l.olist_id: l for l in Mirror.search(
            [('account_id', '=', self.id)])}
        criados = atualizados = 0
        for prod in olist_client.list_produtos(self.sudo().token):
            olist_id = str(prod.get('id') or '')
            if not olist_id:
                continue
            vals = {
                'codigo': (prod.get('codigo') or '').strip(),
                'name': prod.get('nome') or '',
                'situacao': prod.get('situacao') or '',
            }
            linha = existentes.get(olist_id)
            if linha and linha.match_origin == 'manual' and linha.product_id:
                # Casamento feito por gente NÃO se desfaz aqui. Metade do
                # catálogo do Olist é livro que existe no Odoo com outro ISBN,
                # e casá-los é trabalho de horas: se a releitura do catálogo
                # reescrevesse `product_id` pelo ISBN (que continua não
                # batendo), esse trabalho evaporaria na noite seguinte.
                vals.pop('product_id', None)
            else:
                casado = self._match_product(vals['codigo'])
                vals['product_id'] = casado.id
                vals['match_origin'] = 'isbn' if casado else False
            if linha:
                linha.write(vals)
                atualizados += 1
            else:
                Mirror.create(dict(vals, account_id=self.id, olist_id=olist_id))
                criados += 1
        self._carimba_relogio('last_catalogue_pull')
        _logger.info("Olist %s: espelho com %s novos e %s atualizados.",
                     self.name, criados, atualizados)
        return self.env['olist.product']._notificacao(
            _("Catálogo lido"),
            _("%(novos)s novos, %(upd)s atualizados. O saldo vem pelo cron ou "
              "pelo botão 'Ler saldo' das linhas escolhidas.",
              novos=criados, upd=atualizados), 'success')

    def _check_writable(self):
        """Barra qualquer escrita enquanto a conta estiver em somente leitura.

        Uma trava só, no caminho por onde toda escrita passa. Não há ambiente
        de homologação no Olist (a conta é uma só, e virar a chave de ambiente
        derruba a emissão real - §9.2), então o interruptor tem de estar do
        nosso lado, e vem ligado.
        """
        self.ensure_one()
        if self.read_only:
            raise UserError(_(
                "A conta %s está em modo SOMENTE LEITURA: o módulo lê o Olist "
                "e mostra a divergência, mas não escreve. Desligue 'Somente "
                "leitura' na conta quando quiser deixar a sincronia escrever.",
                self.name))

    def _match_product(self, codigo):
        """Produto do Odoo com esse ISBN, na empresa desta conta.

        Só o casamento pelo código de barras — cru e, se falhar, sem os
        separadores: o catálogo do Olist tem código gravado das duas formas
        (`9788587329960` e `978-85-9582-035-7`) e o `barcode` do Odoo é sem.
        Nada de aproximar por nome aqui: um casamento errado neste ponto manda
        o estoque de um livro para outro. Aproximar por título é o trabalho da
        SUGESTÃO, que não casa nada sozinha.
        """
        if not codigo:
            return self.env['product.product']
        Product = self.env['product.product'].with_context(
            allowed_company_ids=[self.company_id.id])
        achado = Product.search([('barcode', '=', codigo)], limit=1)
        if achado:
            return achado
        digitos = re.sub(r'\D', '', codigo)
        if digitos and digitos != codigo:
            return Product.search([('barcode', '=', digitos)], limit=1)
        return achado

    def _find_mirror(self, codigo=None, olist_id=None):
        """A linha do espelho de catálogo deste item. Mesma ordem de chaves.

        Existe para o item do pedido saber a que livro do CATÁLOGO pertence,
        mesmo quando esse livro ainda não tem produto no Odoo — é isso que
        permite dizer "este livro que não casa vendeu 40 exemplares", que é a
        informação que decide o que casar primeiro.
        """
        self.ensure_one()
        Mirror = self.env['olist.product']
        if olist_id:
            linha = Mirror.search([('account_id', '=', self.id),
                                   ('olist_id', '=', str(olist_id))], limit=1)
            if linha:
                return linha
        if codigo:
            digitos = re.sub(r'\D', '', codigo)
            if digitos:
                for linha in Mirror.search([('account_id', '=', self.id),
                                            ('codigo', '!=', False)]):
                    if re.sub(r'\D', '', linha.codigo or '') == digitos:
                        return linha
        return Mirror.browse()

    def _resolve_product(self, codigo=None, olist_id=None):
        """O produto do Odoo para um item do Olist — pela ordem certa de chaves.

        O ESPELHO vem antes do ISBN, e essa ordem é a coisa importante aqui.
        Metade do catálogo do Olist não casa por ISBN (reedição com código
        novo de um lado e cadastro velho do outro), e é por isso que existe o
        casamento à mão. Se cada superfície fosse procurar por ISBN por conta
        própria, esse trabalho serviria só para o estoque: um pedido do mesmo
        livro continuaria travado, e ninguém entenderia por quê.

        O espelho é, portanto, o de-para da integração. A ordem:

        1. `olist_id` — o id interno, chave exata, sem grafia para errar;
        2. `codigo` no espelho, comparado sem separadores;
        3. o ISBN direto no `barcode`, para o que ainda não está espelhado.
        """
        self.ensure_one()
        Mirror = self.env['olist.product']
        if olist_id:
            linha = Mirror.search([('account_id', '=', self.id),
                                   ('olist_id', '=', str(olist_id))], limit=1)
            if linha.product_id:
                return linha.product_id
        if codigo:
            digitos = re.sub(r'\D', '', codigo)
            linhas = Mirror.search([('account_id', '=', self.id),
                                    ('product_id', '!=', False),
                                    ('codigo', '!=', False)])
            for linha in linhas:
                if re.sub(r'\D', '', linha.codigo or '') == digitos:
                    return linha.product_id
        return self._match_product(codigo)

    # ------------------------------------------------------------------
    # Pedidos: o sentido de volta (Olist -> Odoo)
    # ------------------------------------------------------------------
    def _compute_order_count(self):
        Order = self.env['olist.order']
        for account in self:
            total = Order.search_count([('account_id', '=', account.id)])
            lidos = Order.search_count([('account_id', '=', account.id),
                                        ('detalhe_lido_em', '!=', False)])
            account.order_count = total
            account.order_pending_count = Order.search_count(
                [('account_id', '=', account.id), ('state', '=', 'nao_importado')])
            account.order_detail_coverage = "%s de %s (%s%%)" % (
                lidos, total, int(100 * lidos / total) if total else 0)

    def action_read_all_order_details(self):
        """Lê o detalhe de TODOS os pedidos que ainda não têm. Caro.

        Uma chamada por pedido: ~mil pedidos são mais de meia hora de cota.
        Existe porque a coluna "Vendido" da tela de catálogo só vale quando a
        cobertura é alta — decidir o que casar olhando um piso é decidir no
        escuro. É varredura de uma vez, não rotina: o cron mantém em dia daí
        para a frente.
        """
        self.ensure_one()
        pendentes = self.env['olist.order'].search([
            ('account_id', '=', self.id), ('detalhe_lido_em', '=', False)])
        lidos = sum(1 for pedido in pendentes if pedido._read_detail())
        return self.env['olist.order']._notificacao(
            _("Detalhe dos pedidos"),
            _("%(n)s de %(t)s lidos. Cobertura agora: %(c)s",
              n=lidos, t=len(pendentes), c=self.order_detail_coverage),
            'success')

    @api.model
    def _for_current_company(self):
        """A conta Olist da empresa corrente, para os botões das telas de lista.

        As telas de Pedidos e Estoque não sabem de conta nenhuma — quem as abre
        quer "trazer o que o Olist tem", e a conta é detalhe de configuração.
        Resolver aqui, por empresa, é o que evita um seletor de conta em toda
        tela; e sem conta o erro aponta para onde criá-la, em vez de sair
        escolhendo a de outra empresa (a regra do §10.5).
        """
        company = self.env.company
        account = self.search([('company_id', '=', company.id)], limit=1)
        if not account:
            raise UserError(_(
                "A empresa %s não tem conta Olist. Crie uma em "
                "Olist > Configurações > Contas.", company.display_name))
        return account

    def action_pull_orders(self):
        """Varredura BARATA: enche o espelho com a listagem de pedidos.

        Dez chamadas para mil pedidos. O que não vem aqui é o canal de venda —
        ele só existe no detalhe, uma chamada por pedido — e por isso as linhas
        nascem em "Falta ler o detalhe". A tela serve para escolher quais
        detalhar, e o cron faz o resto aos poucos.
        """
        self.ensure_one()
        return self._pull_orders(interactive=True)

    def _pull_orders(self, interactive=False, desde=None):
        self.ensure_one()
        Order = self.env['olist.order']
        token = self.sudo().token
        novos = atualizados = 0
        for dados in olist_client.list_pedidos(token, desde=desde):
            olist_id = str(dados.get('id') or '')
            if not olist_id:
                continue
            vals = {
                'numero': dados.get('numero') or False,
                'data_pedido': self._data_br(dados.get('data_pedido')),
                'situacao': dados.get('situacao') or False,
                'valor': float(dados.get('valor') or 0.0),
                'cliente_nome': dados.get('nome') or False,
                'numero_ecommerce': dados.get('numero_ecommerce') or False,
                # O rastreio vem na LISTAGEM — dez chamadas trazem o de mil
                # pedidos. É o dado mais barato da integração inteira, e o que
                # o atendimento mais pede.
                'codigo_rastreamento': dados.get('codigo_rastreamento') or False,
                'url_rastreamento': dados.get('url_rastreamento') or False,
            }
            # `active_test=False` não é detalhe: quem guarda a unicidade
            # (account_id, olist_id) é o BANCO, que vê tudo — então a busca
            # que a protege tem de ver tudo também. Sem isto, o pedido que a
            # casa ARQUIVOU some da busca, o sync tenta criá-lo de novo e a
            # trava derruba a leitura inteira: "Este pedido do Olist já está
            # espelhado nesta conta" (staging, 24/08/2026, com 769 dos 1.132
            # pedidos arquivados). Arquivar é a saída que o manual oferece
            # para o histórico que não interessa; ela não pode custar o botão.
            existente = Order.with_context(active_test=False).search(
                [('account_id', '=', self.id), ('olist_id', '=', olist_id)],
                limit=1)
            if existente:
                # A situação muda com o tempo (Enviado -> Entregue -> Cancelado)
                # e é o único campo da listagem que interessa reescrever.
                existente.write(vals)
                atualizados += 1
            else:
                Order.create(dict(vals, account_id=self.id, olist_id=olist_id))
                novos += 1

        # `sudo` no CARIMBO, não na operação: quem lê pedidos é o Operador do
        # Olist (comercial), e ele não tem — nem deve ter — escrita na ficha da
        # conta, que é onde moram o token e a trava "Somente leitura". A data
        # da última leitura é contabilidade do próprio ato, não decisão de
        # configuração; negá-la faria o botão inteiro falhar por um relógio.
        self._carimba_relogio('last_orders_pull')
        _logger.info("Olist %s: %s pedidos novos, %s atualizados.",
                     self.name, novos, atualizados)
        if not interactive:
            return {'novos': novos, 'atualizados': atualizados}
        return self.env['olist.order']._notificacao(
            _("Pedidos lidos"),
            _("%(n)s novos, %(a)s atualizados. Selecione linhas e use "
              "'Ler detalhe' para trazer o canal de venda.",
              n=novos, a=atualizados), 'success')

    @staticmethod
    def _data_br(texto):
        """dd/mm/aaaa -> date. O Olist não fala ISO nas listagens."""
        if not texto:
            return False
        try:
            dia, mes, ano = str(texto).split(' ')[0].split('/')
            return fields.Date.to_date("%s-%s-%s" % (ano, mes, dia))
        except (ValueError, TypeError):
            return False

    def _find_team(self, canal):
        """O `crm.team` que já se chama assim, se houver. NÃO cria.

        Serve a uma coisa só: pré-preencher a linha nova do espelho de canais
        quando o nome de lá coincide com um canal de venda que a casa já tem.
        É conveniência, não regra — e por isso o nome inteiro tem de bater.

        Procura inclusive entre os arquivados e os globais: o prod tem
        `Marketplaces`, `eBay` e `Website` guardados, e apontar para o que já
        existe é o contrário de inventar um segundo com o mesmo nome. O
        arquivado NÃO é reativado aqui: quem decide que um canal voltou a
        existir é a casa, não a leitura de uma API.
        """
        self.ensure_one()
        canal = (canal or '').strip()
        if not canal:
            return self.env['crm.team']
        return self.env['crm.team'].with_context(active_test=False).search([
            ('name', '=ilike', canal),
            ('company_id', 'in', [False, self.company_id.id]),
        ], limit=1)

    def _resolve_team(self, canal):
        """O canal de venda da casa para este canal do Olist. NUNCA cria.

        Aqui `crm.team` é canal de clientela, não time de gente — o mesmo
        vocabulário que `sale.order.team_id` e a ficha do cliente já usam na
        casa (liber_partner_commercial).

        A resposta sai do ESPELHO DE CANAIS (`olist.channel`), e só dele. Até
        18/08/2026 este método casava por nome e, falhando, criava um
        `crm.team` com o nome que o Olist tivesse mandado: foi assim que
        nasceu o canal 98 "Hedra" da EdLab Press no staging, único ativo da
        empresa enquanto os canais legítimos estavam arquivados. Uma leitura
        de API não decide a taxonomia comercial da casa.

        Vazio é resposta legítima: canal ainda não mapeado devolve nada, e o
        pedido entra sem canal em vez de estourar. A pendência fica visível na
        tela de Canais do Olist, que é onde ela se resolve.
        """
        self.ensure_one()
        canal = (canal or '').strip()
        if not canal:
            return self.env['crm.team']
        return self.env['olist.channel']._find_or_create(self, canal).team_id

    def action_map_channels(self):
        """Abre o espelho de canais, registrando antes o que os pedidos já disseram.

        Não cria canal de venda nenhum — registra no espelho os nomes que o
        Olist usou e leva a pessoa à tela onde o par se escolhe. É o gêmeo do
        "Map units from orders" do módulo da Amazon: descobrir é do módulo,
        decidir é da casa.
        """
        self.ensure_one()
        Channel = self.env['olist.channel']
        for pedido in self.env['olist.order'].search([
                ('account_id', '=', self.id), ('canal', '!=', False)]):
            Channel._find_or_create(self, pedido.canal, pedido.plataforma)
        return {
            'type': 'ir.actions.act_window',
            'name': _("Canais do Olist — %s", self.name),
            'res_model': 'olist.channel',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
            'context': {'default_account_id': self.id},
        }

    def _resolve_partner(self, doc, nome, email, canal):
        """O contato do Odoo para este comprador.

        Com CPF/CNPJ, o comprador é uma pessoa de verdade e vira ficha própria,
        casada pelo documento. Sem documento, cai num contato genérico do canal
        — e isso não é desleixo: o Mercado Livre com frequência não entrega o
        dado do comprador, e inventar uma ficha por apelido de marketplace enche
        o cadastro de gente que não existe e nunca mais se concilia.

        CNPJ manda ser empresa (14 dígitos), CPF manda ser pessoa — a regra da
        casa, aplicada só na criação.

        A busca é por `vat_digits`, não por `vat`: o cadastro guarda o documento
        pontuado (e esta base tem até hífen invisível no meio), o Olist manda
        `171.037.078-55`, e comparar as duas grafias cruas nunca acerta — o que
        criaria uma ficha nova para um cliente que já existe. `vat_digits` é o
        campo que o próprio import de XML já usa para achar a contraparte.
        """
        self.ensure_one()
        Partner = self.env['res.partner']
        digitos = Partner._vat_digits(doc)
        if digitos:
            achado = Partner.search([('vat_digits', '=', digitos)], limit=1)
            if achado:
                return achado
            return Partner.create({
                'name': nome or doc,
                # Grava como o Olist mandou: a normalização é do `vat_digits`,
                # e guardar o original preserva o que a fonte disse.
                'vat': doc or digitos,
                'email': email or False,
                'is_company': len(digitos) == 14,
                'company_id': False,
            })
        rotulo = _("Clientes %s", canal or _("Olist"))
        generico = Partner.search([('name', '=', rotulo)], limit=1)
        if generico:
            return generico
        return Partner.create({'name': rotulo, 'is_company': True,
                               'company_id': False})

    def action_open_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Pedidos do Olist — %s", self.name),
            'res_model': 'olist.order',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
            'context': {'default_account_id': self.id},
        }

    @api.model
    def cron_pull_orders(self):
        """Diário: relê a janela recente da listagem e detalha o que falta.

        Só a janela: reler mil pedidos todo dia é cota jogada fora, e pedido
        antigo não muda mais. O detalhe é buscado apenas para as linhas que
        ainda não o têm, com teto por rodada — a cota é dividida com o ERP e
        os marketplaces.
        """
        for account in self.search([]):
            try:
                desde = False
                if account.last_orders_pull:
                    desde = (account.last_orders_pull - timedelta(days=7)
                             ).strftime('%d/%m/%Y')
                account._pull_orders(interactive=False, desde=desde)
                faltando = self.env['olist.order'].search([
                    ('account_id', '=', account.id),
                    ('detalhe_lido_em', '=', False),
                ], limit=50)
                for pedido in faltando:
                    pedido._read_detail()
            except Exception as exc:  # uma conta ruim não para as outras
                _logger.exception("Olist: leitura de pedidos falhou em %s: %s",
                                  account.name, exc)

    def action_read_all_saldos(self):
        """Lê o saldo de TODAS as linhas do espelho. Caro: ~1 chamada por livro."""
        self.ensure_one()
        linhas = self.env['olist.product'].search([('account_id', '=', self.id)])
        lidas = sum(1 for linha in linhas if linha._read_saldo())
        self._carimba_relogio('last_stock_pull')
        return self.env['olist.product']._notificacao(
            _("Saldos lidos"), _("%s linha(s).", lidas), 'success')

    @api.model
    def cron_pull_stock_window(self):
        """4x ao dia: só o que MUDOU no Olist desde a última leitura.

        A releitura por janela do módulo da Amazon, aqui: uma chamada devolve
        os produtos cujo saldo se mexeu (venda no marketplace, ajuste na mão
        de lá). O espelho envelhece pouco e a cota quase não é tocada.

        Ela nunca ESCREVE - nem quando a conta já saiu do somente-leitura.
        Manter o espelho fresco e decidir sincronizar são dois atos, e só o
        segundo é de gente.
        """
        for account in self.search([]):
            try:
                account._pull_stock_window()
            except Exception as exc:  # uma conta ruim não para as outras
                _logger.exception("Olist janela de estoque falhou em %s: %s",
                                  account.name, exc)

    # O Olist recusa janela maior que isto: "Somente podem ser listados os
    # registros de atualização dos últimos 30 dias". Descoberto em 18/08/2026
    # tentando semear o espelho com uma janela de dez anos.
    JANELA_MAXIMA_DIAS = 30

    def _pull_stock_window(self):
        self.ensure_one()
        desde = self.last_stock_pull or (
            fields.Datetime.now() - timedelta(days=2))
        # Cron parado por mais de um mês pediria uma janela que o Olist
        # recusa, e a recusa derrubaria a rodada inteira. O teto é dele.
        limite = fields.Datetime.now() - timedelta(days=self.JANELA_MAXIMA_DIAS)
        if desde < limite:
            desde = limite
        # O Olist fala em horário local; `last_stock_pull` é UTC. Converter -
        # e com fuso fixo, nunca o do usuário, que num cron é vazio e cai em
        # UTC calado (a lição do §6-quater).
        local = pytz.utc.localize(desde).astimezone(OLIST_TZ)
        mudados = olist_client.list_atualizacoes_estoque(
            self.sudo().token, local.strftime("%d/%m/%Y %H:%M:%S"))
        Mirror = self.env['olist.product']
        tocadas = 0
        for prod in mudados:
            linha = Mirror.search([('account_id', '=', self.id),
                                   ('olist_id', '=', str(prod.get('id')))],
                                  limit=1)
            if not linha:
                continue
            linha.write({
                'saldo_olist': float(prod.get('saldo') or 0.0),
                'saldo_olist_date': fields.Datetime.now(),
            })
            tocadas += 1
        self._carimba_relogio('last_stock_pull')
        _logger.info("Olist %s: janela trouxe %s produto(s) alterados.",
                     self.name, tocadas)
        return tocadas + self._reler_saldos_mais_velhos()

    def _grava_ja(self, processados=0, restantes=None):
        """Grava o progresso e devolve quantos SEGUNDOS ainda cabem no ciclo.

        Mesma guarda e mesma razão do `olist.order._grava_ja`: quem define o
        orçamento é o executor do cron, não nós; fora de um cron devolve
        infinito; em teste não commita, porque é o rollback por caso que isola
        os testes uns dos outros.
        """
        if tools.config['test_enable'] or modules.module.current_test:
            return float('inf')
        return self.env['ir.cron']._commit_progress(
            processados, remaining=restantes)

    def _reler_saldos_mais_velhos(self):
        """Com o tempo que sobrar do ciclo, relê os saldos mais desatualizados.

        A janela incremental não basta, e isso foi medido em 20/08/2026:
        `lista.atualizacoes.estoque` devolveu **zero** produtos numa janela de
        29 dias, numa conta que vendeu no período. Tudo indica que ela reporta
        só as alterações feitas VIA API — e nós nunca escrevemos estoque. Se
        for isso, a janela jamais enxergará uma venda.

        Então o espelho converge pelo outro caminho: cada rodada gasta o que
        sobra do ciclo relendo as linhas cujo saldo está mais velho (uma
        chamada por livro, ~2,2 s). Não é elegante, é honesto — e com quatro
        rodadas por dia o catálogo inteiro se renova em poucos dias, sem
        nenhuma rodada estourar o tempo.
        """
        self.ensure_one()
        CUSTO = 6
        # Fora de um cron isto devolve infinito, e aí não varremos: o botão da
        # tela não pode virar vinte minutos de leitura sem ninguém pedir.
        restante = self._grava_ja()
        if restante == float('inf'):
            return 0
        linhas = self.env['olist.product'].search(
            [('account_id', '=', self.id)],
            order='saldo_olist_date asc nulls first', limit=200)
        # O que falta, declarado antes da primeira leitura — a mesma lição do
        # push: numa re-execução dentro do job o progresso nasce zerado, e uma
        # passada sem tempo que não declara nada vira "remaining 0", que o
        # executor lê como serviço completo.
        restante = self._grava_ja(0, restantes=len(linhas))
        relidas = 0
        for linha in linhas:
            if restante < CUSTO:
                break
            if linha._read_saldo():
                relidas += 1
            restante = self._grava_ja(1)
        # A fila declarada acima é enchimento do tempo que sobra, não trabalho
        # pendente: o mais velho que não coube espera a rodada seguinte, seis
        # horas adiante. Encerrar a passada sem zerá-la deixava um resto
        # positivo, que o executor lê como "partially done" e reexecuta em
        # seguida — no prod isso virou milhares de rodadas por dia (22 a
        # 30/08/2026), e a escrita por minuto na conta derrubava o push, o
        # pull de NFe e o espelho de pedidos por erro de serialização.
        self._grava_ja(0, restantes=0)
        if relidas:
            _logger.info("Olist %s: %s saldo(s) relidos por antiguidade.",
                         self.name, relidas)
        return relidas

    def action_open_mirror(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Estoque: Olist × Odoo (%s)", self.name),
            'res_model': 'olist.product',
            'view_mode': 'list,form',
            'domain': [('account_id', '=', self.id)],
            'context': {'default_account_id': self.id,
                        'search_default_diverge': 1},
        }

    def _push_all_stock(self, interactive=False):
        """Push on-hand to Olist for every product that IS in Olist, here.

        The `olist_produto_id` filter is the whole "do not create products in
        Olist" rule in one line: a product Odoo knows but Olist does not is
        simply skipped, never sent. And because that id is company-dependent,
        the same filter also means "in THIS company's Olist account" - a book
        mirrored only for another company is not swept up here.

        The whole search and every push run pinned to this account's company
        (see product_template._in_olist_company): on-hand must mean on hand in
        this company, not the group's total.
        """
        self.ensure_one()
        self._check_writable()
        CUSTO = 6
        # Num cron isto devolve os segundos que ainda cabem no ciclo; no botão
        # da tela, infinito. A diferença não é de estilo: a varredura inteira
        # são ~580 chamadas a ~2,2 s, uns vinte minutos, e nenhum ciclo de cron
        # aguenta isso. Sem orçamento ela estourava o tempo, o Odoo derrubava a
        # transação e NADA subia - foi o que aconteceu no prod nas noites de
        # 19, 20 e 21/08/2026 ("Job 'Olist: push stock (balanço)' (58) timed
        # out", falhas=3, e na terceira o executor passa a pular o cron).
        restante = float('inf') if interactive else self._grava_ja()
        orcado = restante != float('inf')
        if orcado and self._varreu_nesta_rodada():
            # Já subiu tudo nesta rodada: o tempo é das outras contas. Antes
            # desta guarda o cursor zerado mandava a conta recomeçar do início
            # na passada seguinte, e como a EdLab Press vem primeiro ela
            # tomava o ciclo inteiro — a N1-Site recebia só as sobras (14
            # livros em 48 h, 18/11/2026). Sai sem declarar nada: a fila de
            # quem ainda tem o que subir é que conta.
            return {'ok': 0, 'errors': 0, 'parou': False, 'pulou': True}
        products = self._stock_push_products()
        if orcado:
            cursor = self.stock_push_cursor
            products = products.filtered(lambda p: p.id > cursor)
            if not cursor:
                # Cursor no zero = varredura nova: o placar recomeça.
                self.stock_push_ok_corrida = 0
                self.stock_push_erros_corrida = 0
        if orcado:
            # O tamanho da fila, dito ANTES de qualquer envio — inclusive numa
            # passada que não envia nada. O executor dá ciclos de DEZ segundos
            # (MIN_TIME_PER_JOB) e re-executa a ação DENTRO do mesmo job com um
            # progresso NOVO, zerado: o `_grava_ja()` de abertura, sem
            # `restantes`, gravava remaining=0 nesse registro virgem, e uma
            # passada sem tempo terminava dizendo "done 0, remaining 0" — que
            # para o executor é trabalho CONCLUÍDO. Foi assim que o push de
            # 21/08 às 21:27 subiu 3 livros e foi dispensado até o dia
            # seguinte. Com o que falta declarado, a passada vazia devolve
            # "parcialmente feito" e o reagendamento é imediato.
            restante = self._grava_ja(0, restantes=len(products))

        ok, errors, parou = 0, [], False
        for feitos, product in enumerate(products):
            if orcado and restante < CUSTO:
                parou = True
                break
            try:
                status, detail = product._push_stock_to_olist(self)
            except Exception as exc:  # never let one product abort the sweep
                status, detail = 'ERR', str(exc)
            if status == 'OK':
                ok += 1
            else:
                errors.append("%s: %s" % (
                    product.default_code or product.display_name, detail))
            if orcado:
                if status == 'OK':
                    self.stock_push_ok_corrida += 1
                else:
                    self.stock_push_erros_corrida += 1
                    self.stock_push_erro_exemplo = errors[-1][:500]
                # Gravado A CADA livro: se o tempo estourar mesmo assim, o que
                # já subiu está salvo e a próxima rodada continua daqui.
                self.stock_push_cursor = product.id
                restante = self._grava_ja(
                    1, restantes=len(products) - feitos - 1)
        if orcado and not parou:
            # Catálogo varrido inteiro: a próxima NOITE recomeça do começo —
            # não a próxima passada desta mesma rodada (`_varreu_nesta_rodada`).
            self.stock_push_cursor = 0
            self.stock_push_done = fields.Datetime.now()
            self.stock_push_ok_ultima = self.stock_push_ok_corrida
            self.stock_push_erros_ultima = self.stock_push_erros_corrida
            cron_id = self.env.context.get('cron_id')
            if cron_id:
                self.stock_push_rodada = self.env['ir.cron'].sudo().browse(
                    cron_id).nextcall

        # DIRETO, e não pelo `_carimba_relogio`: esta rotina é DONA da linha
        # -- ela reescreve o `stock_push_cursor` a cada livro e ainda o zera
        # logo acima. Um cursor à parte commitaria no meio do voo e derrubaria
        # a transação que o chamou, que é exatamente o que aconteceu em
        # 11/09/2026 às 02:46: o `stock_push_cursor = 0` foi recusado com
        # `could not serialize access` por causa do carimbo que eu mesmo
        # tinha acabado de mudar de lugar. O cursor próprio serve a quem toca
        # a linha UMA vez, no fim; aqui ele vira tiro no pé.
        self.last_stock_push = fields.Datetime.now()
        _logger.info(
            "Olist %s: stock pushed for %s products, %s error(s)%s.",
            self.name, ok, len(errors),
            " (parou no id %s, continua na próxima rodada)"
            % self.stock_push_cursor if parou else "")
        if not interactive:
            return {'ok': ok, 'errors': len(errors), 'parou': parou}

        msg = _("%(ok)s produto(s) atualizados, %(err)s com erro.",
                ok=ok, err=len(errors))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Olist: estoque"),
                'message': msg,
                'type': 'success' if not errors else 'warning',
                'sticky': bool(errors),
            },
        }

    def _flag_cancelled(self, panel, nota):
        """Mark an already-imported NFe as cancelled, on the API's authority.

        The proper source is the procEventoNFe document, which carries the
        protocol and the justification - the v2 API does not serve it, so those
        stay empty and the event is stamped as coming from the API. The money
        figure is what matters here: an uncancelled cancelled note overstates
        revenue.
        """
        self.ensure_one()
        Event = self.env['nfe.xml.cancel.event'].sudo()
        if not Event.search_count([('key', '=', panel.key)]):
            Event.create({
                'key': panel.key,
                'nfe_id': panel.id,
                'desc_evento': _("Cancelada pela API do Olist (sem XML de "
                                 "evento)"),
                'company_id': self.company_id.id,
            })
        panel.write({'is_cancelled': True, 'status': 'cancelled'})
        panel.message_post(body=_(
            "Marcada como cancelada pela API do Olist (nota %s).",
            nota.get('id')))
