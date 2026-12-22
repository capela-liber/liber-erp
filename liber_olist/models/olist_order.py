# -*- coding: utf-8 -*-

import json
import logging
import re
import time
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models, modules, tools
from odoo.exceptions import UserError
from odoo.tools import float_compare

from . import olist_client

_logger = logging.getLogger(__name__)


def so_numero(valor):
    """Número como o Olist manda: '13.20' (string), 49 (int), '' (vazio).

    O `valor_desconto` chega como número cru e o `valor_frete` como string —
    no mesmo pedido. Um `float()` direto atravessa os dois casos de hoje e
    estoura no dia em que vier com vírgula.
    """
    if isinstance(valor, (int, float)):
        return float(valor)
    try:
        return float((valor or '').strip().replace(',', '.'))
    except ValueError:
        return 0.0


def so_digitos(valor):
    """Só os dígitos — ISBN e CPF/CNPJ chegam formatados de jeitos diferentes.

    O item do pedido traz o ISBN COM hífen (`978-85-7715-835-5`) enquanto o
    catálogo traz sem, e o `barcode` do Odoo é sem. Comparar as duas grafias
    cruas perde livro que existe dos dois lados.
    """
    return re.sub(r'\D', '', valor or '')


class OlistOrder(models.Model):
    """O espelho do pedido do Olist — o que ELES dizem que foi vendido.

    Mesma disciplina do espelho de catálogo (`olist.product`): isto não é o
    pedido do Odoo, é a leitura do pedido de lá, com a data em que foi lida.
    Guardado, dá para filtrar, conferir e escolher o que importar; calculado
    na hora, não daria tela nenhuma.

    A leitura vem em DOIS passos, e a divisão não é preguiça: a listagem custa
    uma chamada por 100 pedidos e traz quase tudo, mas o **canal de venda** só
    existe no detalhe, uma chamada por pedido. Varrer ~1000 detalhes é mais de
    meia hora de cota — preço que não se paga para abrir uma tela. Por isso:
    varredura barata enche o espelho, e o detalhe se busca sobre as linhas que
    a pessoa escolheu (ou pelo cron, aos poucos).

    Ver liber_olist/NOTES.md §12.
    """
    _name = 'olist.order'
    _inherit = ['mail.thread']
    _description = "Espelho de pedido do Olist"
    _order = 'data_pedido desc, numero desc'
    _rec_name = 'numero'

    # O gesto de IGNORAR parte do histórico (dono, 19/08/2026): arquivar.
    # Reversível, e o arquivado some de tudo — fila, auditoria, Relatório,
    # contadores — sem apagar nada. O filtro Arquivados o traz de volta.
    active = fields.Boolean(default=True)

    account_id = fields.Many2one(
        'olist.account', string="Conta", required=True, ondelete='cascade',
        index=True)
    company_id = fields.Many2one(
        related='account_id.company_id', store=True, index=True)

    olist_id = fields.Char("ID Olist", required=True, index=True)
    numero = fields.Char("Número", index=True)
    data_pedido = fields.Date("Data do pedido", index=True)
    situacao = fields.Char("Situação no Olist")
    valor = fields.Float("Valor no Olist")

    # --- o cliente, como o Olist o descreve -----------------------------
    cliente_nome = fields.Char("Cliente")
    cliente_doc = fields.Char("CPF/CNPJ")
    cliente_email = fields.Char("E-mail")
    cliente_uf = fields.Char("UF")

    # --- o canal (o bloco `ecommerce`) ----------------------------------
    canal = fields.Char(
        "Canal no Olist", index=True,
        help="`ecommerce.nomeEcommerce` — o nome do marketplace/loja como o "
             "Olist o informa. Guardado como texto, cru: é o que ELES dizem. "
             "O canal do Odoo é o campo ao lado.")
    numero_ecommerce = fields.Char("Nº no marketplace")
    team_id = fields.Many2one(
        'crm.team', string="Canal de Venda",
        help="O canal do Odoo (crm.team) correspondente. Aqui `crm.team` é "
             "canal de clientela, não time de gente — mesmo vocabulário que "
             "`sale.order.team_id` já usa na casa.")

    # --- a plataforma, que a API diz e o painel não precisa dizer ------
    plataforma = fields.Char(
        "Plataforma", index=True,
        help="`intermediador.nome` — a plataforma por trás do canal: Shopify, "
             "Mercado Livre. O canal é o nome da loja ('Minha Loja'); a plataforma "
             "é onde ela roda. São coisas diferentes e a API devolve as duas.")
    marcadores = fields.Char(
        "Marcadores", help="As etiquetas do pedido no Olist (ex.: '1ª venda').")

    # --- entrega: o que o Olist sabe do pacote -------------------------
    # Vem na LISTAGEM, não no detalhe — dez chamadas trazem o rastreio de mil
    # pedidos. É o dado mais barato da integração e o que o atendimento mais
    # pede quando o comprador pergunta "cadê meu livro?".
    codigo_rastreamento = fields.Char("Código de rastreio", index='btree_not_null')
    url_rastreamento = fields.Char("Link de rastreio")
    transportadora = fields.Char("Transportadora")
    forma_frete = fields.Char("Serviço de frete")
    data_envio = fields.Date("Enviado em")
    data_prevista = fields.Date("Previsão de entrega")
    data_entrega = fields.Date("Entregue em")
    data_faturamento = fields.Date("Faturado em")
    forma_envio = fields.Char("Modalidade de envio")
    deposito = fields.Char("Depósito no Olist")
    entrega_cidade = fields.Char("Cidade de entrega")
    entrega_uf = fields.Char("UF de entrega")
    valor_frete = fields.Float("Valor do frete")
    valor_desconto = fields.Float(
        "Desconto no Olist",
        help="O desconto que o marketplace deu no pedido inteiro — cupom, "
             "brinde, promoção. Ele vem do pedido, não do item: o Olist não "
             "diz de qual livro o desconto saiu.")

    xml_status = fields.Selection([
        ('sem_nota', "Sem nota no Olist"),
        ('sem_xml', "Nota emitida, XML não arquivado"),
        ('arquivado', "XML arquivado"),
    ], string="Situação do XML", compute='_compute_nfe_panel', store=True,
        index=True,
        help="Três estados, e a diferença entre os dois últimos é a que "
             "importa: 'nota emitida, XML não arquivado' quer dizer que o "
             "Olist emitiu e nós ainda não puxamos o documento — o pedido "
             "está fiscalmente resolvido lá e sem lastro aqui.")

    id_nota_fiscal = fields.Char("ID da nota no Olist", index='btree_not_null')
    nfe_panel_id = fields.Many2one(
        'nfe.xml.panel', string="NFe", compute='_compute_nfe_panel',
        store=True,
        help="A nota deste pedido, se já tiver entrado pelo sync de XML. O "
             "vínculo é o id da nota no Olist, que já gravamos no painel.")

    partner_id = fields.Many2one('res.partner', string="Contato no Odoo")
    invoice_id = fields.Many2one(
        'account.move', string="Fatura no Odoo", index='btree_not_null',
        copy=False,
        help="A fatura montada a partir do XML da nota. Ela não emite nada: "
             "quando chega aqui, a SEFAZ já autorizou o documento e o que se "
             "faz é registrar o fato no razão.")
    sale_order_id = fields.Many2one('sale.order', string="Pedido no Odoo",
                                    index='btree_not_null')
    line_ids = fields.One2many('olist.order.line', 'order_id', string="Itens")

    # A nota que o Olist não entrega, e o motivo que ele deu. Sem isto o
    # pedido volta à fila a cada duas horas para sempre, e ninguém na tela
    # entende por que ele não anda.
    xml_indisponivel_motivo = fields.Char(
        "Nota indisponível", readonly=True, copy=False,
        help="O que o Olist respondeu ao ser perguntado pelo XML desta nota. "
             "'Nota Fiscal não autorizada' quer dizer que a SEFAZ nunca a "
             "autorizou: não há XML, e não vai haver.")
    xml_indisponivel_em = fields.Datetime(
        "Recusado em", readonly=True, copy=False, index='btree_not_null',
        help="Quando o Olist recusou. A varredura só tenta de novo depois de "
             "uma semana — a nota pode ser autorizada mais tarde, mas não "
             "adianta perguntar de duas em duas horas.")

    # ------------------------------------------------------------------
    # A bonificação: o pedido que veio de graça
    # ------------------------------------------------------------------
    # Regra do dono (01/09/2026): "se veio com zero, foi bonificado". Livro
    # mandado a influenciador entra no marketplace com a forma de pedido, mas
    # não é venda -- e importá-lo como venda produziu, no prod, doze faturas
    # de mercadoria que ninguém comprou.
    #
    # O zero é do PEDIDO, nunca da linha. Dezenove pedidos PAGOS do prod têm
    # uma linha de valor zero (o brinde que acompanha a compra); olhar a linha
    # transformaria venda em bonificação.
    e_bonificacao = fields.Boolean(
        "Bonificação", compute='_compute_e_bonificacao', store=True, index=True,
        help="O pedido veio do Olist sem valor nenhum: livro dado, não "
             "vendido. Ele não entra como venda -- entra pela raia da "
             "bonificação, com a ficha B000 e a nota de remessa.")
    # Char, e não Many2one: a ficha mora no capela_influencers, que este
    # módulo não exige. O nome basta para o estado saber que o pedido já foi
    # tratado, e a ponte (liber_olist_bonus) guarda a referência de verdade.
    # Só para a TELA saber dizer que o documento está cancelado. Sem eles o
    # botão anuncia "Pedido no Odoo S63438" com o mesmo ar de sempre, e quem
    # lê conclui que a venda existe.
    sale_order_state = fields.Selection(
        related='sale_order_id.state', string="Situação do pedido de venda")
    invoice_state = fields.Selection(
        related='invoice_id.state', string="Situação da fatura")
    bonus_ref = fields.Char(
        "Ficha de bonificação", readonly=True, copy=False, index='btree_not_null',
        help="O B000 que recebeu este pedido. Preenchido pela ponte da "
             "bonificação; aqui serve para o pedido contar como tratado.")

    @api.depends('valor')
    def _compute_e_bonificacao(self):
        moeda = self.env.company.currency_id
        for pedido in self:
            pedido.e_bonificacao = moeda.is_zero(pedido.valor or 0.0)

    detalhe_lido_em = fields.Datetime("Detalhe lido em", readonly=True)
    detalhe_pendente = fields.Boolean(
        "Na fila de leitura", index='btree_not_null', copy=False,
        help="Marcado para o cron ler o detalhe de madrugada. A leitura na "
             "tela é síncrona e o navegador (ou o túnel na frente dele) "
             "derruba requisição longa: ler 80 pedidos leva ~2,5 min e não "
             "chega ao fim. O que passa do lote entra nesta fila.")
    raw_json = fields.Text(
        "Payload cru", readonly=True,
        help="A resposta do Olist como veio. Nunca editada e nunca lida por "
             "lógica de negócio: é cache auditável de rede, para conferir "
             "depois o que exatamente chegou.")

    state = fields.Selection([
        ('sem_detalhe', "Falta ler o detalhe"),
        ('cancelado', "Cancelado no Olist"),
        # 'anterior_corte' é VOCABULÁRIO MORTO desde 22/08/2026 (o corte e o
        # Consolidar histórico saíram — eram andaime da migração e o dono
        # mandou removê-los do produto). A chave fica na Selection até a
        # limpeza final porque o banco ainda guarda linhas antigas com ela:
        # tirá-la antes do recompute quebraria a leitura desses registros.
        ('anterior_corte', "Histórico"),
        # O rótulo é ação, não descrição: "A importar" é o mesmo nome do
        # filtro padrão e do contador da conta — o operador lê o badge
        # amarelo e sabe o que fazer, sem traduzir "não importado" de cabeça.
        ('nao_importado', "A importar"),
        ('importado', "Importado"),
    ], string="Situação", compute='_compute_state', store=True, index=True)

    despachavel = fields.Boolean(
        "Pronto para a fila", compute='_compute_despachavel',
        search='_search_despachavel',
        help="O pedido pode entrar na fila de despacho? Quem responde é a "
             "política das Definições: 'Só com nota' exige a nota emitida no "
             "Olist; 'Com ou sem nota' aceita o pedido assim que ele chega.")
    a_despachar = fields.Boolean(
        "A despachar", compute='_compute_a_despachar', store=True, index=True,
        help="Nota emitida e o pedido ainda sem registro completo aqui: "
             "importar é o clique que zera — cria a venda, conclui a entrega "
             "na caixa Marketplaces, lança a fatura e o recebimento. O "
             "trabalho físico do pacote é dirigido pelo painel do Olist; o "
             "Odoo registra.")

    itens_sem_produto = fields.Integer(
        "Livros não localizados", compute='_compute_itens_sem_produto',
        store=True, index='btree_not_null',
        help="Quantos itens deste pedido não têm produto casado no Odoo. "
             "Enquanto for maior que zero, o pedido NÃO importa — entraria "
             "com menos livros do que teve, e o número ficaria errado para "
             "sempre sem ninguém perceber.")

    divergencia_valor = fields.Float(
        "Divergência de valor", compute='_compute_state', store=True,
        help="Valor no Olist menos o total do pedido no Odoo. Frete e "
             "desconto do Olist não viram linha aqui, então uma diferença "
             "pequena é esperada — e fica visível em vez de silenciosa.")

    _olist_id_account_uniq = models.Constraint(
        'unique(account_id, olist_id)',
        "Este pedido do Olist já está espelhado nesta conta.")

    @api.depends('id_nota_fiscal', 'account_id')
    def _compute_nfe_panel(self):
        Panel = self.env['nfe.xml.panel']
        for pedido in self:
            painel = False
            tem_nota = bool(pedido.id_nota_fiscal
                            and pedido.id_nota_fiscal != '0')
            if tem_nota:
                painel = Panel.search([
                    ('olist_nota_id', '=', pedido.id_nota_fiscal),
                    ('olist_account_id', '=', pedido.account_id.id),
                ], limit=1)
            pedido.nfe_panel_id = painel or False
            if not tem_nota:
                pedido.xml_status = 'sem_nota'
            elif painel:
                pedido.xml_status = 'arquivado'
            else:
                pedido.xml_status = 'sem_xml' 

    @api.depends('line_ids.product_id')
    def _compute_itens_sem_produto(self):
        for pedido in self:
            pedido.itens_sem_produto = len(
                pedido.line_ids.filtered(lambda l: not l.product_id))

    @api.depends('sale_order_id', 'sale_order_id.amount_total', 'valor',
                 'situacao', 'detalhe_lido_em', 'bonus_ref')
    def _compute_state(self):
        for pedido in self:
            pedido.divergencia_valor = 0.0
            if pedido.bonus_ref:
                # Bonificação tratada é pedido resolvido. Sem isto ele voltaria
                # eternamente à fila do "A importar" -- e a cada rodada alguém
                # tentaria transformá-lo em venda outra vez.
                pedido.state = 'importado'
            elif pedido.sale_order_id:
                pedido.state = 'importado'
                pedido.divergencia_valor = (
                    pedido.valor - pedido.sale_order_id.amount_total)
            elif (pedido.situacao or '').strip().lower() == 'cancelado':
                # Cancelado no Olist não é pendência: não se importa, e não
                # deve ficar pesando na fila do que falta trazer.
                pedido.state = 'cancelado'
            elif not pedido.detalhe_lido_em:
                pedido.state = 'sem_detalhe'
            else:
                pedido.state = 'nao_importado'

    @api.depends('state', 'situacao', 'id_nota_fiscal',
                 'sale_order_id.picking_ids.state')
    def _compute_a_despachar(self):
        for pedido in self:
            pendente = (
                pedido.state not in ('anterior_corte', 'cancelado')
                and bool(pedido.id_nota_fiscal)
                and pedido.id_nota_fiscal != '0'
                # O que o Olist PROVA que saiu não é a despachar — mas
                # "Enviado" não prova nada: é o nascimento da etiqueta.
                and (pedido.situacao or '').strip()
                not in self.SITUACOES_FORA_DA_CASA)
            if pendente and pedido.sale_order_id:
                saidas = pedido.sale_order_id.picking_ids.filtered(
                    lambda p: p.state != 'cancel')
                # Importado: quem responde é a entrega da casa. Sem nenhuma
                # saída (importou fora do corte) não há o que despachar por
                # aqui — o pacote daquele é assunto do histórico.
                pendente = bool(saidas) and any(
                    p.state != 'done' for p in saidas)
            pedido.a_despachar = pendente

    @api.model
    def _despacho_exige_nota(self):
        """Política das Definições: despachar exige a nota do Olist?

        'com_nota' (padrão) mantém o desenho original — a caixa viaja com a
        DANFE, então sem nota não há fila. 'sem_nota' deixa o pacote sair
        antes dela; a fatura alcança o pedido quando o XML chegar
        (_completar_faturas_pendentes, chamado pelo sync).
        """
        politica = self.env['ir.config_parameter'].sudo().get_param(
            'liber_olist.despacho_politica', 'com_nota')
        return politica != 'sem_nota'

    def _compute_despachavel(self):
        exige = self._despacho_exige_nota()
        for pedido in self:
            # A bonificação não espera nota, e a fila tem de concordar com o
            # import. "Só com nota" é política de VENDA -- a caixa viajar com
            # a DANFE. O livro dado sai de qualquer jeito, e trinta e dois dos
            # zerados o Olist despachou sem emitir nota nenhuma. Deixar a fila
            # barrá-los enquanto o Importar os aceita seria a mesma
            # incoerência vista na tela do dev em 02/09/2026: uma fila de
            # despacho que nunca mostra o que há para despachar.
            pedido.despachavel = (
                (not exige) or pedido.e_bonificacao or bool(
                    pedido.id_nota_fiscal and pedido.id_nota_fiscal != '0'))

    def _search_despachavel(self, operator, value):
        # Search em vez de domínio fixo na view: a política é configuração, e
        # mudar a opção nas Definições tem de mudar a fila NA HORA — um
        # domínio gravado no XML só mudaria com -u.
        # O Odoo 19 normaliza ('=', True) para ('in', [True]) antes de chamar
        # o search do campo — sem tratar o 'in', a fila sai INVERTIDA.
        if operator in ('in', 'not in'):
            if isinstance(value, (list, tuple)):
                value = any(value)
            operator = '=' if operator == 'in' else '!='
        positivo = (operator == '=') == bool(value)
        if not self._despacho_exige_nota():
            return [] if positivo else [('id', '=', False)]
        if positivo:
            return ['|', ('e_bonificacao', '=', True),
                    '&', ('id_nota_fiscal', '!=', False),
                    ('id_nota_fiscal', '!=', '0')]
        return ['&', ('e_bonificacao', '=', False),
                '|', ('id_nota_fiscal', '=', False),
                ('id_nota_fiscal', '=', '0')]

    # ------------------------------------------------------------------
    # Ler o Olist (leitura)
    # ------------------------------------------------------------------
    def action_pull_from_olist(self):
        """Traz os pedidos do Olist para esta tela. Dez chamadas, só leitura.

        Este é o botão que precisa aparecer com a lista VAZIA — é a primeira
        coisa que se faz aqui, e é quando ele mais serve. Por isso vai com
        `display="always"` na view: sem isso o Odoo o guarda no bloco de ações
        de seleção, que só aparece com linhas marcadas.

        E NÃO leva `@api.model`, por mais que pareça: num botão o cliente web
        manda os ids como primeiro argumento, e o `call_kw` só os retira do
        `args` quando o método NÃO é `@api.model` (odoo/service/model.py:82).
        Com o decorador, a lista de ids sobra como argumento posicional e a
        tela quebra com "takes 1 positional argument but 2 were given" -- o
        que um teste que chame o método direto no modelo não pega.
        """
        conta = self.env['olist.account']._for_current_company()
        return conta._pull_orders(interactive=True)

    def action_fetch_xml(self):
        """Puxa e arquiva o XML da nota DESTES pedidos. Uma chamada por linha.

        O caminho direto que faltava. Até aqui o XML só chegava pela varredura
        da conta inteira (`action_sync`), que percorre as ~1000 notas para
        achar as que faltam — cara e desproporcional quando a pergunta é "traga
        o XML deste pedido aqui", e o pedido já sabe o id da nota.

        Não reimplementa nada: usa o mesmo `_ingest_xml` do upload manual, com
        a mesma deduplicação por chave de acesso e a mesma prova de empresa
        pelo CNPJ do emitente. Rodar duas vezes não duplica.
        """
        trazidos, jah, erros = 0, 0, []
        for pedido in self:
            status, detalhe = pedido._fetch_xml()
            if status == 'OK':
                trazidos += 1
            elif status == 'JA':
                jah += 1
            else:
                erros.append("%s: %s" % (pedido.numero or pedido.olist_id, detalhe))
        if not erros:
            return False
        return self._notificacao(
            _("Busca parcial"),
            _("%(n)s trazidos, %(e)s sem XML:\n%(lista)s",
              n=trazidos, e=len(erros), lista="\n".join(erros[:8])),
            'warning', sticky=True)

    @staticmethod
    def _chave_do_xml(xml):
        """A chNFe lida DIRETO do documento, sem o juiz do dedupe no meio."""
        import xml.etree.ElementTree as ET
        ns = '{http://www.portalfiscal.inf.br/nfe}'
        try:
            el = ET.fromstring(xml).find('.//%schNFe' % ns)
            return el.text if el is not None else False
        except Exception:
            return False

    def _fetch_xml(self):
        """(status, detalhe) — 'OK', 'JA' (já arquivado) ou 'ERR'."""
        self.ensure_one()
        if not self.id_nota_fiscal or self.id_nota_fiscal == '0':
            return 'ERR', _("o Olist ainda não emitiu nota para este pedido")
        if self.nfe_panel_id:
            return 'JA', _("já arquivado")

        Panel = self.env['nfe.xml.panel'].sudo()
        try:
            xml = olist_client.get_nota_xml(self.account_id.sudo().token,
                                            self.id_nota_fiscal)
        except olist_client.NotaSemXml as recusa:
            # Resposta DEFINITIVA: não há XML e não vai haver. Carimbar é o
            # que tira o pedido da fila e diz na tela por quê — insistir a
            # cada duas horas só queima cota e trava a varredura atrás dele.
            self.write({'xml_indisponivel_motivo': recusa.motivo,
                        'xml_indisponivel_em': fields.Datetime.now()})
            return 'ERR', recusa.motivo
        if not xml:
            # Ausência aqui é ambígua: nota pendente (sem chave, logo sem XML)
            # ou cota estourada. O cliente já insiste antes de desistir, então
            # chegar aqui quer dizer "não veio mesmo" — e isso se diz, não se
            # confunde com "não existe".
            return 'ERR', _("nota sem XML (pendente no Olist, ou cota estourada)")

        # A empresa sai do CNPJ do emitente, nunca de quem chamou: é o que
        # impede uma nota de ser arquivada na empresa errada quando há mais de
        # uma conta alimentando o mesmo banco.
        company = Panel._company_from_xml(xml)
        if company != self.company_id:
            return 'ERR', _(
                "a nota é da empresa %s, não de %s",
                company.name or _("nenhuma conhecida"), self.company_id.name)

        if self.xml_indisponivel_em:
            # Veio depois de ter sido recusada: a nota foi autorizada nesse
            # meio-tempo. O carimbo sai, senão ele mentiria na tela para sempre.
            self.write({'xml_indisponivel_motivo': False,
                        'xml_indisponivel_em': False})
        painel = Panel._ingest_xml(
            xml, "olist-%s.xml" % self.id_nota_fiscal, company=company,
            source='olist',
            extra_vals={'olist_account_id': self.account_id.id,
                        'olist_nota_id': str(self.id_nota_fiscal)})
        if not painel:
            # O dedupe devolveu False: o XML JÁ está no painel — veio pelo
            # legado, sem saber de que nota do Olist é. Adotar aqui é o que
            # faltava (o 699, 19/08/2026). A chave sai DIRETO do XML: o
            # validador (is_valid_xml_and_nfe_key) devolve False também para
            # duplicado — perguntar a ele é perguntar a quem se recusa a
            # responder exatamente no caso que queremos tratar (o segundo
            # furo do mesmo 699, achado porque o teste mockava o validador
            # e o mock mentia).
            chave = self._chave_do_xml(xml)
            orfao = Panel.search([('key', '=', chave)], limit=1) if chave else Panel
            if orfao and not orfao.olist_nota_id:
                orfao.write({'olist_nota_id': str(self.id_nota_fiscal),
                             'olist_account_id': self.account_id.id})
                painel = orfao
                _logger.info("Olist: painel %s adotado pela nota %s (pedido %s)",
                             orfao.id, self.id_nota_fiscal, self.numero)
        if not painel:
            # Honestidade no retorno: sem painel não houve arquivamento — o
            # log de sucesso incondicional escondeu o furo por três cliques.
            return 'ERR', _(
                "o XML veio mas não pôde ser arquivado nem adotado — abra o "
                "log do servidor para o motivo")
        # E LÊ na hora. A ingestão só arquiva o arquivo: quem extrai itens,
        # valor e CFOP é o `action_import_xml_file`, que normalmente roda pelo
        # cron do liber_nfe_xml. Esperar o cron significaria arquivar o XML e
        # não conseguir faturar em seguida -- foi o que aconteceu no pedido
        # 1006 em 17/08/2026: "o XML não tem itens lidos", com a nota ali ao
        # lado.
        painel.action_import_xml_file()
        # O painel novo casa por `olist_nota_id`; o campo é calculado e
        # armazenado, então precisa ser recomputado para a tela mudar de estado.
        self.invalidate_recordset(['nfe_panel_id', 'xml_status'])
        self.modified(['id_nota_fiscal'])
        self._carimbar_canal_na_nota()
        _logger.info("Olist: XML da nota %s arquivado (pedido %s)",
                     self.id_nota_fiscal, self.numero)
        return 'OK', _("arquivado")

    # Quantos cabem numa requisição. A ~1,8s por pedido, 25 dão ~45s e sobra
    # folga para o teto de ~100s que o túnel impõe. Passar disso não é
    # otimismo, é perder o lote inteiro: em 17/08/2026 uma leitura de 80
    # estourou o tempo e o rollback desfez os 80.
    LOTE_INTERATIVO = 25

    def _grava_ja(self, processados=0, restantes=None):
        """Grava o progresso e devolve quantos SEGUNDOS ainda cabem no ciclo.

        `ir.cron._commit_progress` faz as duas coisas: commita e informa ao
        executor quanto já foi feito. Um cron que reporta progresso é tratado
        como "parcialmente feito" e **reagendado na hora** para continuar; um
        que só demora é marcado como travado — foi o que aconteceu de
        18 para 19/08/2026, com "Job 'Olist: ler detalhe' timed out" às 21:32,
        22:46, 00:46 e 02:47, até alguém desativar os cinco crons.

        Eu tinha inventado um orçamento de 60 minutos. O orçamento não é meu:
        é o executor que o define, e é ele que este método devolve.

        Fora de um cron (o botão da tela) devolve infinito e apenas commita.
        Em teste não commita: o framework proíbe, e o rollback por caso é o
        que isola os testes uns dos outros.
        """
        if tools.config['test_enable'] or modules.module.current_test:
            return float('inf')
        return self.env['ir.cron']._commit_progress(
            processados, remaining=restantes)

    def action_read_detail(self):
        """Lê o detalhe das linhas escolhidas — as que couberem agora.

        O que passa do lote vai para a FILA do cron, em vez de derrubar a
        requisição. E cada leitura é gravada na hora: se o tempo estourar
        mesmo assim, o que já foi lido está salvo — o rollback de uma
        transação única é o que fez 80 leituras virarem zero.
        """
        alvo, adiados = self, self.browse()
        if len(self) > self.LOTE_INTERATIVO:
            alvo = self[:self.LOTE_INTERATIVO]
            adiados = self[self.LOTE_INTERATIVO:]

        lidos = 0
        for pedido in alvo:
            if pedido._read_detail():
                lidos += 1
                # Grava já: o próximo pedido pode ser o que estoura o tempo.
                pedido._grava_ja()

        if not adiados:
            # Sem ação de retorno: o cliente web recarrega o registro sozinho,
            # em silêncio (view_button_hook.js: onClose -> reload). O `reload`
            # explícito recarrega a PÁGINA e é ele que pisca a tela.
            return False
        adiados.write({'detalhe_pendente': True})
        adiados._grava_ja()
        return self._notificacao(
            _("Lido o que cabia; o resto ficou na fila"),
            _("%(n)s lidos agora. Os outros %(f)s entraram na fila e o cron "
              "os lê de madrugada — a leitura na tela não aguenta mais que "
              "isso sem estourar o tempo.", n=lidos, f=len(adiados)),
            'warning', sticky=True)

    def action_queue_detail(self):
        """Põe as linhas escolhidas na fila, sem ler nada agora."""
        self.write({'detalhe_pendente': True})
        return self._notificacao(
            _("Na fila"),
            _("%s pedido(s) serão lidos pelo cron das 2h.", len(self)),
            'success', recarregar=False)

    @api.model
    def cron_read_details(self, minutos=None):
        """Esvazia a fila de leitura, no ritmo que o executor permite.

        Sem orçamento inventado: `_grava_ja` devolve quantos segundos restam
        no ciclo, e cada pedido custa ~2,2 s (o espaçamento da cota, §17). O
        laço para quando o próximo pedido não cabe — e o Odoo, vendo progresso
        reportado, reagenda o cron na hora para continuar de onde parou.

        É assim que mil pedidos entram sem nenhuma rodada estourar o tempo. O
        parâmetro `minutos` ficou por compatibilidade com o cron antigo e é
        ignorado.
        """
        pendentes = self.search([('detalhe_pendente', '=', True)])
        if not pendentes:
            # Fila vazia: aproveita a janela para os que nunca foram lidos.
            pendentes = self.search([('detalhe_lido_em', '=', False),
                                     ('situacao', '!=', 'Cancelado')],
                                    order='data_pedido desc')
        if not pendentes:
            return 0

        # Margem sobre o custo de um pedido: começar o que não cabe é como
        # não ter parado.
        CUSTO = 6
        restante = self._grava_ja(restantes=len(pendentes))
        lidos = 0
        for pedido in pendentes:
            if restante < CUSTO:
                _logger.info("Olist: ciclo cheio com %s lidos; %s seguem na "
                             "fila para a próxima rodada.",
                             lidos, len(pendentes) - lidos)
                break
            try:
                if pedido._read_detail():
                    lidos += 1
            except Exception as exc:  # um pedido ruim não para a fila
                _logger.exception("Olist: falha lendo o pedido %s: %s",
                                  pedido.numero, exc)
            pedido.detalhe_pendente = False
            restante = pedido._grava_ja(1)
        _logger.info("Olist: cron de detalhe leu %s pedido(s).", lidos)
        return lidos
    def cron_pull_missing_xmls(self):
        """Busca, nota a nota, o XML que a listagem do Olist não entrega.

        O `cron_sync` da conta varre `notas.fiscais.pesquisa.php` e importa o
        que a LISTAGEM oferece. Medido no prod em 03/09/2026, essa listagem
        devolve 1.023 notas -- e o painel já tem 1.122. Ela é incompleta, e de
        forma intercalada: 763 pedidos com nota emitida ficaram sem XML, com
        ids de nota DENTRO da mesma faixa dos que vieram, espalhados de
        fevereiro a setembro. Não é recorte de data nem janela: a listagem
        simplesmente não os traz, e por isso o cron reportava "0 imported,
        1023 already known" a cada duas horas, indefinidamente.

        O caminho por nota sempre existiu -- `_fetch_xml` busca pelo
        `id_nota_fiscal` do próprio pedido -- mas ninguém o percorria em lote:
        só o botão da tela e o Importar o chamavam, um de cada vez.

        Uma chamada de rede por nota, no ritmo que o executor permite, como a
        leitura de detalhe. Os mais RECENTES primeiro: é a nota de agosto que
        alguém está esperando para faturar, não a de fevereiro.
        """
        # Uma semana antes de insistir numa nota que o Olist já recusou. A
        # nota pode ser autorizada depois -- não é impossível, é só improvável
        # de duas em duas horas. Sem esta janela, as recusadas ocupam a frente
        # da fila para sempre e nada atrás delas anda: foi o que aconteceu em
        # 03/09/2026, quando a varredura parou na primeira e não passou dali.
        limite = fields.Datetime.now() - timedelta(days=7)
        pendentes = self.search([
            ('xml_status', '=', 'sem_xml'),
            ('id_nota_fiscal', '!=', False),
            ('id_nota_fiscal', '!=', '0'),
            '|', ('xml_indisponivel_em', '=', False),
                 ('xml_indisponivel_em', '<', limite),
        ], order='data_pedido desc')
        if not pendentes:
            return 0

        # Mesma margem da leitura de detalhe, e pelo mesmo motivo: começar o
        # que não cabe no ciclo é como não ter parado.
        CUSTO = 6
        restante = self._grava_ja(restantes=len(pendentes))
        trazidos = falhas = 0
        for pedido in pendentes:
            if restante < CUSTO:
                _logger.info(
                    "Olist XML: ciclo cheio com %s trazido(s); %s seguem para "
                    "a próxima rodada.", trazidos, len(pendentes) - trazidos)
                break
            try:
                status, detalhe = pedido._fetch_xml()
                if status == 'OK':
                    trazidos += 1
                elif status == 'ERR':
                    falhas += 1
                    _logger.info("Olist XML: pedido %s sem nota (%s).",
                                 pedido.numero, detalhe)
            except Exception as exc:  # uma nota ruim não para a fila
                falhas += 1
                _logger.exception("Olist XML: falha no pedido %s: %s",
                                  pedido.numero, exc)
            restante = pedido._grava_ja(1)
        # A nota que acabou de chegar pode ser a que um pedido já despachado
        # esperava para faturar. Sem isto, o XML entra e a fatura continua
        # devendo até a madrugada seguinte.
        completadas = self.env['olist.order']._completar_faturas_pendentes()
        _logger.info("Olist XML: %s trazido(s), %s sem nota, %s fatura(s) "
                     "completada(s).", trazidos, falhas, completadas)
        return trazidos

    def _read_detail(self):
        self.ensure_one()
        token = self.account_id.sudo().token
        dados = olist_client.get_pedido(token, self.olist_id)
        if dados is None:
            return False
        self._absorve_detalhe(dados)
        return True

    def _absorve_detalhe(self, dados):
        """Grava o detalhe no espelho — sem criar nada no Odoo ainda."""
        self.ensure_one()
        ecommerce = dados.get('ecommerce') or {}
        cliente = dados.get('cliente') or {}
        canal = (ecommerce.get('nomeEcommerce') or '').strip()
        vals = {
            'situacao': dados.get('situacao') or self.situacao,
            'canal': canal or False,
            'numero_ecommerce': (ecommerce.get('numeroPedidoEcommerce')
                                 or dados.get('numero_ecommerce') or False),
            'id_nota_fiscal': dados.get('id_nota_fiscal') or False,
            'cliente_nome': cliente.get('nome') or self.cliente_nome,
            'cliente_doc': cliente.get('cpf_cnpj') or False,
            'cliente_email': cliente.get('email') or False,
            'cliente_uf': cliente.get('uf') or False,
            'codigo_rastreamento': (dados.get('codigo_rastreamento')
                                    or self.codigo_rastreamento),
            'url_rastreamento': (dados.get('url_rastreamento')
                                 or self.url_rastreamento),
            'transportadora': dados.get('nome_transportador') or False,
            'plataforma': (dados.get('intermediador') or {}).get('nome') or False,
            'marcadores': ", ".join(
                (m.get('marcador') or {}).get('descricao') or ''
                for m in (dados.get('marcadores') or [])) or False,
            'data_prevista': self.account_id._data_br(dados.get('data_prevista')),
            'data_entrega': self.account_id._data_br(dados.get('data_entrega')),
            'data_faturamento': self.account_id._data_br(
                dados.get('data_faturamento')),
            'forma_envio': dados.get('forma_envio') or False,
            'deposito': dados.get('deposito') or False,
            'entrega_cidade': (dados.get('endereco_entrega') or {}).get('cidade')
                              or (dados.get('cliente') or {}).get('cidade') or False,
            'entrega_uf': (dados.get('endereco_entrega') or {}).get('uf')
                          or (dados.get('cliente') or {}).get('uf') or False,
            'forma_frete': dados.get('forma_frete') or dados.get('forma_envio') or False,
            'data_envio': self.account_id._data_br(dados.get('data_envio')),
            'valor_frete': so_numero(dados.get('valor_frete')),
            'valor_desconto': so_numero(dados.get('valor_desconto')),
            'detalhe_lido_em': fields.Datetime.now(),
            'detalhe_pendente': False,
            'raw_json': json.dumps(dados, ensure_ascii=False, indent=1),
        }
        if canal:
            # A DESCOBERTA acontece aqui, que é onde o nome do canal chega. A
            # linha do espelho nasce (é registro do que o Olist disse, e é
            # barato); o canal de venda da casa, não — ele vem do mapeamento,
            # e vazio é resposta legítima: o pedido entra sem canal e a
            # pendência fica visível na tela de Canais do Olist.
            espelho = self.env['olist.channel']._find_or_create(
                self.account_id, canal, vals.get('plataforma') or None)
            vals['team_id'] = espelho.team_id.id
        self.write(vals)
        self._sincroniza_linhas(dados.get('itens') or [])

    def _sincroniza_linhas(self, itens):
        """Reescreve os itens a partir do que veio. O espelho reflete, não acumula.

        Com uma exceção deliberada: o casamento feito à mão sobrevive. O que o
        Olist manda (código, descrição, quantidade, valor) é reescrito sem
        pena, porque a verdade dele é a dele. Qual produto do Odoo é aquele
        livro, não — essa é a nossa leitura, e apagá-la a cada releitura
        devolveria ao comercial um pedido que ele já tinha consertado.
        """
        self.ensure_one()
        # Guardado ANTES do unlink, pela mesma chave com que o item se
        # reconhece: o id do Olist quando existe, senão o ISBN sem
        # separadores (o pedido manda com hífen, o cadastro não).
        casados_a_mao = {}
        for antiga in self.line_ids.filtered('product_manual'):
            casados_a_mao[self._chave_do_item(
                antiga.codigo, antiga.olist_produto_id)] = antiga.product_id.id
        self.line_ids.unlink()
        for bloco in itens:
            item = bloco.get('item') or bloco
            codigo = (item.get('codigo') or '').strip()
            # Pelo ESPELHO primeiro (id interno, depois código), e só então
            # pelo ISBN. O item do pedido traz o `id_produto` do Olist — a
            # chave exata — e o espelho é onde mora o casamento à mão. Sem
            # isso, um livro casado a dedo no catálogo continuaria travando os
            # pedidos dele, e o trabalho de casar não teria servido para nada.
            produto = self.account_id._resolve_product(
                codigo=codigo, olist_id=item.get('id_produto'))
            espelho = self.account_id._find_mirror(
                codigo=codigo, olist_id=item.get('id_produto'))
            # O automático tem preferência: se o cadastro foi consertado, ele
            # passou a achar sozinho, e é essa a resposta boa. A escolha à mão
            # é a rede embaixo, para o ISBN que nunca vai casar.
            manual = casados_a_mao.get(
                self._chave_do_item(codigo, item.get('id_produto')))
            self.env['olist.order.line'].create({
                'mirror_id': espelho.id,
                'order_id': self.id,
                'codigo': codigo,
                'descricao': item.get('descricao') or '',
                'quantidade': float(item.get('quantidade') or 0),
                'valor_unitario': float(item.get('valor_unitario') or 0),
                'olist_produto_id': item.get('id_produto') or False,
                'product_id': produto.id if produto else (manual or False),
                'product_manual': bool(not produto and manual),
            })
        self._registra_itens_sem_produto()

    @staticmethod
    def _chave_do_item(codigo, olist_id):
        """Como um item se reconhece entre duas leituras do mesmo pedido."""
        if olist_id:
            return 'olist:%s' % olist_id
        return 'isbn:%s' % re.sub(r'\D', '', codigo or '')

    def _registra_itens_sem_produto(self):
        """Anota no histórico quais livros não foram localizados.

        O bloqueio da importação já existia, mas ele acontecia lá adiante, numa
        notificação que some da tela. Quem lê o pedido semanas depois precisa
        saber POR QUE ele nunca entrou — e o lugar onde essa pergunta se faz é
        o próprio pedido, não o log do servidor.
        """
        self.ensure_one()
        faltando = self.line_ids.filtered(lambda l: not l.product_id)
        if not faltando:
            return False
        # Markup, e não str: `_()` devolve texto puro, e o `message_post`
        # ESCAPA texto puro -- a mensagem saía com as tags à mostra no chatter
        # (visto em 18/08/2026). O `%` do Markup escapa sozinho o que vem de
        # fora (código e descrição chegam do Olist), então o caminho seguro e
        # o caminho legível são o mesmo.
        linhas = Markup("").join(
            Markup("<li><b>%s</b> — %s (qtd %s)</li>") % (
                item.codigo or _("sem código"),
                item.descricao or '', int(item.quantidade or 0))
            for item in faltando)
        self.message_post(body=Markup(_(
            "<p>%(n)s livro(s) deste pedido não foram localizados no Odoo. "
            "Enquanto faltarem, o pedido não é importado — ele entraria com "
            "menos livros do que teve.</p><ul>%(lista)s</ul>"
            "<p>Case-os na tela <b>Produtos</b> (o código do Olist pode ser o "
            "ISBN antigo do mesmo livro) e leia o detalhe outra vez.</p>")) % {
                'n': len(faltando), 'lista': linhas})
        return True

    # ------------------------------------------------------------------
    # Trazer para o Odoo (escrita, e só sobre selecionados)
    # ------------------------------------------------------------------
    def action_import_selected(self):
        """Cria no Odoo o pedido das linhas SELECIONADAS.

        Escreve no Odoo, nunca no Olist — este é o sentido de volta, e a conta
        em modo somente-leitura não impede nada aqui (ela protege a conta
        externa, não a nossa base).

        Um pedido por vez, e um problema numa linha não derruba as outras: o
        que falta produto é dito por extenso, não inventado.
        """
        entraram, erros = 0, []
        for pedido in self:
            try:
                # Um savepoint POR PEDIDO. Sem ele, uma fatura que falha deixa
                # para trás o S que nasceu logo antes: foi o que produziu o
                # S63109 órfão, sem fatura, enquanto a tela dizia "0
                # importados, 1 com problema" (17/08/2026, pedido 1006).
                # Ou entra inteiro — S, fatura e eDoc — ou não entra.
                with self.env.cr.savepoint():
                    if pedido._import_to_odoo():
                        entraram += 1
            except UserError as exc:
                erros.append("%s: %s" % (pedido.numero or pedido.olist_id,
                                         exc.args[0] if exc.args else exc))
        # As vendas de TODOS os selecionados, não só das criadas agora: clicar
        # em "importar" num pedido que já entrou tem de levar ao S dele -- era
        # o caso "nada a fazer", que devolvia notificação vazia com reload de
        # página: o freeze, e a pessoa no mesmo lugar (17/08/2026, pedido 1012).
        vendas = self.sale_order_id
        if not erros and vendas:
            if len(vendas) == 1:
                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'sale.order',
                    'res_id': vendas.id,
                    'view_mode': 'form',
                }
            return {
                'type': 'ir.actions.act_window',
                'name': _("Pedidos importados do Olist"),
                'res_model': 'sale.order',
                'view_mode': 'list,form',
                'domain': [('id', 'in', vendas.ids)],
            }
        if not erros:
            return False    # nada selecionado tinha o que importar
        return self._notificacao(
            _("Importação parcial"),
            _("%(ok)s importados, %(n)s com problema:\n%(lista)s",
              ok=entraram, n=len(erros), lista="\n".join(erros[:8])),
            'warning', sticky=True)

    def _import_to_odoo(self):
        self.ensure_one()
        if self.bonus_ref:
            return False
        if self.sale_order_id:
            # Já tem S. Se lhe falta a fatura, o trabalho está pela metade e o
            # que a pessoa quer ao clicar de novo é COMPLETAR — não ouvir que
            # não há nada a fazer. É o resgate dos pedidos que entraram antes
            # do savepoint acima existir.
            if not self.invoice_id:
                return self._create_invoice()
            return False
        if not self.detalhe_lido_em:
            raise UserError(_("falta ler o detalhe (é dele que vem o canal)"))
        if (self.situacao or '').strip().lower() == 'cancelado':
            raise UserError(_("cancelado no Olist — não se importa"))
        if not self.line_ids:
            raise UserError(_("sem itens"))

        # Sem XML, quem decide é a política das Definições. 'Só com nota'
        # (padrão): a nota é a verdade fiscal da venda e é dela que a fatura
        # nasce (§16) — importar sem ela produziria um pedido que ninguém
        # consegue faturar depois sem refazer o caminho. 'Com ou sem nota': o
        # pacote não espera o Olist faturar; o S entra sem fatura e o sync a
        # completa quando o XML chegar.
        sem_produto = self.line_ids.filtered(lambda l: not l.product_id)
        if sem_produto:
            # O mesmo princípio do espelho de catálogo: ISBN que não casa é
            # notícia, não motivo para inventar produto. Sem isso, um pedido
            # entraria com menos livros do que teve, e o número ficaria errado
            # para sempre sem ninguém perceber.
            raise UserError(_(
                "ISBN sem produto no Odoo: %s",
                ", ".join(sem_produto.mapped('codigo'))))

        if self.e_bonificacao:
            # Aqui a estrada se bifurca, e ANTES da regra da nota. O "só com
            # nota" é política de VENDA: a fatura nasce do XML, e sem ele não
            # há o que faturar. A bonificação não depende disso -- o livro foi
            # dado, e o registro do que saiu da casa não pode ficar refém de o
            # marketplace ter emitido documento. Quando o XML existe, a nota de
            # remessa nasce dele; quando não existe, a própria ficha B000 sabe
            # emiti-la depois. Deixar o guarda da venda aqui na frente
            # trancaria para sempre os 32 pedidos que o Olist despachou sem
            # nota nenhuma.
            return self._import_bonificacao()

        if self.xml_status == 'sem_xml':
            self._fetch_xml()          # tenta agora; pode ser que já esteja lá
        if self.xml_status != 'arquivado' and self._despacho_exige_nota():
            raise UserError(_(
                "sem XML arquivado (%s). A nota é a verdade fiscal da venda e "
                "a fatura nasce dela — traga o XML antes de importar.",
                dict(self._fields['xml_status'].selection).get(
                    self.xml_status, self.xml_status)))

        pedido_odoo = self.env['sale.order'].create(self._sale_order_vals())
        self.sale_order_id = pedido_odoo
        self._carimbar_posicao_fiscal(pedido_odoo)
        _logger.info("Olist pedido %s -> %s (canal %s)",
                     self.numero, pedido_odoo.name, self.canal or '-')
        self._baixa_estoque_se_for_o_caso()
        if self.xml_status == 'arquivado':
            # A fatura nasce junto: a nota está aqui e não há por que adiar o
            # lançamento. O eDoc é o próprio painel, que a fatura passa a
            # apontar.
            self._create_invoice()
        else:
            # Política 'com ou sem nota': o registro fiscal fica devendo, de
            # propósito. É o sync quem paga a dívida quando o XML chegar
            # (_completar_faturas_pendentes) — alcançando inclusive a entrega
            # que a logística já tiver validado.
            _logger.info("Olist pedido %s: importado sem nota; a fatura fica "
                         "para quando o XML chegar.", self.numero)
        return True

    def _import_bonificacao(self):
        """A raia da bonificação. Quem a percorre é a ponte, não este módulo.

        `liber_olist` sabe RECONHECER a bonificação -- é regra do marketplace,
        e reconhecê-la aqui é o que impede o pedido de virar venda mesmo sem a
        ponte instalada. Mas a ficha B000, a cota, a verba e a nota de remessa
        moram no `capela_influencers`, e exigir esse módulo de quem só quer
        vender no Olist seria acoplar o marketplace ao marketing.

        Recusar é a resposta certa e não a preguiçosa: o pedido fica parado,
        visível, dizendo o que falta. Importá-lo como venda é que seria o
        estrago silencioso.
        """
        raise UserError(_(
            "Pedido %s veio do Olist sem valor: é bonificação, não venda.\n\n"
            "Livro dado entra pela ficha de bonificação (B000), com a nota de "
            "remessa e o CFOP 5910/6910 -- nunca como pedido de venda. Para "
            "que isso aconteça aqui, instale o módulo de ponte "
            "'liber_olist_bonus'.", self.numero or self.olist_id))

    def _carimbar_posicao_fiscal(self, documento):
        """A posição fiscal do marketplace é a da VENDA, e vem das Definições.

        O S do Olist é venda comum -- a nota que o marketplace emitiu diz
        isso, com o CFOP de venda. A posição nasce do padrão da empresa
        (Definições > Faturamento), nunca da ficha do cliente: o comprador de
        marketplace é pessoa física avulsa, cadastro que ninguém parametriza.

        Escrita DEPOIS do create, de propósito: é o que dispara o recálculo de
        imposto das linhas (mesmo motivo do acerto de consignação). Empresa
        sem o padrão preenchido cai no comportamento do Odoo em vez de
        estourar -- importação é fluxo diário e não para por configuração.
        """
        self.ensure_one()
        posicao = self.company_id.sale_fiscal_position_id
        if posicao and not documento.fiscal_position_id:
            documento.fiscal_position_id = posicao

    # ------------------------------------------------------------------
    # O endereço do comprador
    # ------------------------------------------------------------------
    # O pedido sai com a etiqueta do Olist, e a importação nunca precisou do
    # endereço no Odoo: 1.386 de 1.765 vendas do Olist estavam sem CEP (prod,
    # 17/12/2026). Precisa quando o livro sai por outro caminho -- o dropship
    # da Meta, que cota e entrega pelo CEP. O detalhe que já guardamos
    # (raw_json) traz os dois endereços inteiros: o do comprador e o de
    # entrega. Nenhuma chamada a mais ao Olist.

    def _detalhe_dados(self):
        self.ensure_one()
        if not self.raw_json:
            return {}
        try:
            dados = json.loads(self.raw_json)
        except ValueError:
            return {}
        return dados.get('pedido', dados) if isinstance(dados, dict) else {}

    def _endereco_vals(self, bloco):
        """Valores de res.partner para um bloco do detalhe ('cliente' ou
        'endereco_entrega'), ou {} quando o bloco não tem CEP."""
        self.ensure_one()
        end = self._detalhe_dados().get(bloco) or {}
        cep = (end.get('cep') or '').strip()
        if not cep:
            return {}
        rua = (end.get('endereco') or '').strip()
        complemento = (end.get('complemento') or '').strip()
        numero = (end.get('numero') or '').strip() or 'S/N'
        # Sem l10n_br, não há campo de complemento: ele vai na linha da rua,
        # ANTES do número -- quem separa rua e número (a integração da Meta)
        # acha o número no fim, e o apartamento chega à etiqueta.
        if complemento:
            rua = "%s (%s)" % (rua, complemento)
        pais = self.env.ref('base.br', raise_if_not_found=False)
        uf = (end.get('uf') or '').strip().upper()
        estado = pais and uf and self.env['res.country.state'].search(
            [('country_id', '=', pais.id), ('code', '=', uf)], limit=1)
        return {
            'street': "%s, %s" % (rua, numero) if rua else False,
            'street2': (end.get('bairro') or '').strip() or False,
            'zip': cep,
            'city': (end.get('cidade') or '').strip() or False,
            'state_id': estado.id if estado else False,
            'country_id': pais.id if pais else False,
            'phone': (end.get('fone') or '').strip() or False,
            'name': (end.get('nome_destinatario') or end.get('nome')
                     or '').strip() or False,
        }

    def _completa_endereco_do_cliente(self, parceiro):
        """A ficha de quem tem CPF/CNPJ recebe o endereço do comprador --
        só se ela não tem endereço: o que o cadastro já diz não se apaga.
        O contato genérico do canal ("Clientes Mercado Livre") nunca recebe
        endereço: é de muitos compradores."""
        self.ensure_one()
        if not parceiro or not parceiro.vat or parceiro.zip or parceiro.street:
            return
        vals = (self._endereco_vals('cliente')
                or self._endereco_vals('endereco_entrega'))
        vals.pop('name', None)
        if vals:
            parceiro.sudo().write(vals)

    def _contato_de_entrega(self, parceiro):
        """Para onde a venda entrega: a própria ficha, quando o endereço de
        entrega é o dela; senão um contato de entrega do comprador, criado do
        detalhe e reaproveitado quando já existe."""
        self.ensure_one()
        vals = (self._endereco_vals('endereco_entrega')
                or self._endereco_vals('cliente'))
        if not parceiro or not vals:
            return parceiro

        def digitos(cep):
            return ''.join(c for c in (cep or '') if c.isdigit())
        if (digitos(parceiro.zip) == digitos(vals['zip'])
                and (parceiro.street or '') == (vals['street'] or '')):
            return parceiro
        Partner = self.env['res.partner'].sudo()
        achado = Partner.search([
            ('parent_id', '=', parceiro.id), ('type', '=', 'delivery'),
            ('zip', '=', vals['zip']), ('street', '=', vals['street'])],
            limit=1)
        if achado:
            return achado
        vals['name'] = vals['name'] or self.cliente_nome or parceiro.name
        return Partner.create(dict(vals, parent_id=parceiro.id,
                                   type='delivery', company_id=False))

    def _sale_order_vals(self):
        self.ensure_one()
        parceiro = self.account_id._resolve_partner(
            self.cliente_doc, self.cliente_nome, self.cliente_email, self.canal)
        self.partner_id = parceiro
        self._completa_endereco_do_cliente(parceiro)
        entrega = self._contato_de_entrega(parceiro)
        # Última chance de o mapeamento carimbar o pedido: o canal pode ter
        # sido mapeado DEPOIS da leitura do detalhe. Não nasce canal nenhum
        # aqui — canal não mapeado devolve vazio, e o pedido entra sem canal
        # em vez de inventar uma taxonomia que ninguém decidiu.
        if self.canal and not self.team_id:
            self.team_id = self.account_id._resolve_team(self.canal)
        return {
            'partner_id': parceiro.id,
            'partner_shipping_id': entrega.id,
            'company_id': self.company_id.id,
            'team_id': self.team_id.id or False,
            'date_order': fields.Datetime.to_datetime(self.data_pedido),
            # A referência do cliente é o número no marketplace: é por ele que
            # a operação acha o pedido quando o comprador reclama.
            'client_order_ref': self.numero_ecommerce or self.numero,
            'origin': "Olist #%s" % (self.numero or self.olist_id),
            'order_line': [(0, 0, l._sale_line_vals()) for l in self.line_ids],
        }

    def _desconto_de_mercadoria(self):
        """A parte do desconto do Olist que saiu do preço dos livros.

        Há loja que manda o frete grátis como um frete E um desconto do
        mesmo valor, que se anulam: o total do pedido fica igual ao dos
        livros (por exemplo: 1.200,00 de "frete" -- taxas
        somadas ao frete pelo canal -- e 1.200,00 de desconto sobre 300,00 de
        mercadoria). Rateado nos livros, esse desconto deixava as linhas do
        Relatório negativas e o pedido de venda a 100%, embora a nota diga
        300,00.

        A regra é estreita de propósito: só o desconto IGUAL ao frete é lido
        como frete grátis. Um desconto diferente do frete continua sendo da
        mercadoria, porque o pedido sozinho não separa "cupom no livro com
        frete pago" de "frete grátis mais cupom" -- e adivinhar ali erraria
        o primeiro caso, que é o comum.
        """
        self.ensure_one()
        desconto = self.valor_desconto or 0.0
        frete = self.valor_frete or 0.0
        if frete > 0.0 and float_compare(
                desconto, frete, precision_digits=2) == 0:
            return 0.0
        return desconto

    def _frete_cobrado(self):
        """O frete que o comprador pagou neste pedido.

        É o espelho de `_desconto_de_mercadoria`: quando o desconto é igual
        ao frete, o canal deu frete grátis e os dois se anulam -- o comprador
        não pagou frete nenhum. Contar o `valor_frete` cru ali inflaria a
        medida com as taxas que o site soma ao frete (pedido 2934: 1.211,37
        de "frete" sobre 334,80 de livros).
        """
        self.ensure_one()
        frete = self.valor_frete or 0.0
        if frete > 0.0 and float_compare(
                self.valor_desconto or 0.0, frete, precision_digits=2) == 0:
            return 0.0
        return frete

    def _percentual_de_desconto(self):
        """O desconto do Olist como porcentagem, a mesma em todas as linhas.

        O Olist dá o desconto no PEDIDO e não diz de qual livro ele saiu. A
        mesma porcentagem em todas as linhas é o rateio pelo peso de cada uma
        no bruto -- o mesmo do Relatório (`valor_desconto` da linha) --, e o
        total do pedido fecha com o líquido do Olist.

        Até 29/10/2026 o pedido nascia sem desconto nenhum: o Painel mostrava
        a venda do site pelo bruto (S67320: 286,06 onde a nota diz 230,66 de
        mercadoria), enquanto a fatura, que nasce do XML, já vinha certa.
        """
        self.ensure_one()
        bruto = sum((l.quantidade or 0.0) * (l.valor_unitario or 0.0)
                    for l in self.line_ids)
        desconto = self._desconto_de_mercadoria()
        if not bruto or desconto <= 0.0:
            return 0.0
        return min(desconto / bruto * 100.0, 100.0)

    def _acertar_desconto_no_pedido(self):
        """Escreve o desconto do Olist nos pedidos de venda já importados.

        Devolve as linhas que mudaram. Mexe só no `discount`: o preço segue
        bruto (é por ele que a fatura acha a linha do pedido) e a fatura não
        se toca -- ela nasceu do XML e já dizia o desconto.

        Toda linha recebe a porcentagem do Olist, inclusive ZERO: o pedido
        importado também pegava o desconto da lista de preços do parceiro
        (`_compute_discount` do núcleo), e o Painel mostrava a menos uma venda
        que o Olist fez sem desconto.
        """
        mudadas = self.env['sale.order.line']
        for pedido in self.filtered(
                lambda p: p.sale_order_id and not p.e_bonificacao):
            percentual = round(pedido._percentual_de_desconto(), 2)
            venda = pedido.sale_order_id
            linhas = venda.order_line.filtered(
                lambda l: not l.display_type and float_compare(
                    l.discount, percentual, precision_digits=2))
            if not linhas:
                continue
            # Pedido trancado recusa `discount` (campo protegido do núcleo):
            # destranca só para o acerto e devolve como estava.
            trancado = venda.locked
            if trancado:
                venda.locked = False
            linhas.write({'discount': percentual})
            if trancado:
                venda.locked = True
            mudadas |= linhas
        return mudadas

    # As situações do Olist que PROVAM que o pacote saiu da casa: o comprador
    # recebeu, ou a entrega viajou e falhou. "Enviado" NÃO entra, e é o furo
    # que o dono apontou (18/08/2026): o Olist marca Enviado quando a ETIQUETA
    # nasce — o PDF cai na nossa mão e o pacote continua na prateleira,
    # esperando a coleta. Daí em diante, só a CASA sabe se ele saiu.
    SITUACOES_FORA_DA_CASA = ('Entregue', 'Não entregue')

    def _baixa_estoque_se_for_o_caso(self):
        """Confirma a venda e deixa a entrega PRONTA: o pacote é da casa.

        O import registra o negócio (S confirmado, fatura, recebimento) e
        entrega o TRABALHO à logística: a entrega fica Pronta na caixa
        Marketplaces, reservando o exemplar, e é o clique do funcionário —
        embalou, validou — que baixa a prateleira. O push de estoque já
        desconta o reservado, então o livro sai da vitrine no import e do
        estoque físico na validação, cada um na sua hora.

        Só as situações que provam que o pacote SAIU ('Entregue',
        'Não entregue' — ver SITUACOES_FORA_DA_CASA no write()) concluem a
        entrega sozinhas: o mundo confirmando vale por um clique.

        A história desta função dobrou duas vezes e vale registro: em
        18/08/2026 nasceu assim (fila de embalagem); em 19/08 uma conversa
        mal-entendida virou "importar conclui tudo"; em 22/08 o dono
        desfez por escrito — "nada a ver. temos que fazer os pacotes" — e
        este é o desenho que fica. A NOTA não muda em nenhum dos mundos: ela
        já nasceu autorizada no Olist e entra pelo XML.
        """
        self.ensure_one()
        self.sale_order_id.action_confirm()
        # O núcleo carimba "agora" na confirmação (`_prepare_confirmation_
        # values`): o pedido de 20 de agosto importado em 1º de setembro
        # virava pedido de setembro na Análise de Vendas -- 154 assim no prod
        # de 06/09/2026. A data do pedido é a do Olist, e volta aqui.
        if self.data_pedido:
            self.sale_order_id.date_order = fields.Datetime.to_datetime(self.data_pedido)
        self._mover_para_a_caixa_marketplaces()
        for picking in self.sale_order_id.picking_ids:
            if picking.state not in ('done', 'cancel'):
                picking.action_assign()
        # Pacote que o mundo já deu por saído não espera embalagem.
        if (self.situacao or '').strip() in self.SITUACOES_FORA_DA_CASA:
            self._concluir_entregas()
        self._carimba_rastreio()
        return True

    def _mover_para_a_caixa_marketplaces(self):
        """A entrega muda para a caixa Marketplaces (série MP/OUT/).

        Decisão do dono (18/08/2026): o pacote do marketplace é outro
        trabalho — pequeno, pessoa física, etiqueta do Olist — e não pode se
        misturar ao WH/OUT do palete da Amazon. O tipo próprio dá ao depósito
        um cartão só dele no Inventário. Renomeia junto, antes de qualquer
        conclusão: o número precisa contar a série certa desde o começo.
        """
        self.ensure_one()
        tipo = self.account_id._marketplace_picking_type()
        if not tipo:
            return False
        for picking in self.sale_order_id.picking_ids:
            if picking.state in ('done', 'cancel'):
                continue
            if picking.picking_type_id == tipo:
                continue
            picking.write({'picking_type_id': tipo.id,
                           'name': tipo.sequence_id.next_by_id()})
        return True

    def _concluir_entregas(self):
        """Valida as entregas abertas do pedido: o pacote comprovadamente saiu."""
        self.ensure_one()
        for picking in self.sale_order_id.picking_ids:
            if picking.state in ('done', 'cancel'):
                continue
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            picking.button_validate()
        return True

    def write(self, vals):
        """A releitura reconcilia: virou Entregue lá, conclui a entrega aqui.

        Se o funcionário embalar e esquecer de validar, o mundo acaba
        avisando — o comprador recebeu. O Odoo se corrige pela fonte, nunca o
        contrário. Vale para qualquer caminho que atualize a situação:
        listagem, detalhe, cron.
        """
        resultado = super().write(vals)
        if (vals.get('situacao')
                and vals['situacao'].strip() in self.SITUACOES_FORA_DA_CASA):
            for pedido in self.filtered('sale_order_id'):
                abertas = pedido.sale_order_id.picking_ids.filtered(
                    lambda p: p.state not in ('done', 'cancel'))
                if abertas:
                    pedido._concluir_entregas()
        # O rastreio que chega DEPOIS da importação carimba sozinho — era o
        # botão "Carimbar rastreio", aposentado na poda de 19/08/2026: a
        # releitura já traz o código; deixar o carimbo para um clique era
        # pedir que ninguém clicasse.
        if vals.get('codigo_rastreamento'):
            for pedido in self.filtered('sale_order_id'):
                pedido._carimba_rastreio()
        # O canal que chega DEPOIS (o espelho mapeado a posteriori) também
        # alcança a nota, como já alcançava o pedido.
        if vals.get('team_id'):
            self._carimbar_canal_na_nota()
        return resultado

    def _carimba_rastreio(self):
        """Leva o código de rastreio do Olist para a entrega do Odoo.

        No campo do próprio Odoo (`stock.picking.carrier_tracking_ref`), e não
        num campo nosso: é lá que o atendimento e o portal do cliente já olham,
        e é lá que o e-mail de entrega o imprime. Um rastreio guardado só no
        espelho seria um número que ninguém encontra na hora em que é pedido.
        """
        self.ensure_one()
        if not self.codigo_rastreamento or not self.sale_order_id:
            return False
        pickings = self.sale_order_id.picking_ids
        if 'carrier_tracking_ref' not in pickings._fields:
            return False
        marcadas = 0
        for picking in pickings:
            if not picking.carrier_tracking_ref:
                picking.carrier_tracking_ref = self.codigo_rastreamento
                marcadas += 1
        return marcadas

    def action_create_invoice(self):
        """Cria a fatura dos pedidos escolhidos, a partir do XML da nota."""
        feitas, erros = 0, []
        for pedido in self:
            try:
                if pedido._create_invoice():
                    feitas += 1
            except UserError as exc:
                erros.append("%s: %s" % (pedido.numero or pedido.olist_id,
                                         exc.args[0] if exc.args else exc))
        if not erros:
            return False
        return self._notificacao(
            _("Faturamento parcial"),
            _("%(n)s criadas, %(e)s com problema:\n%(lista)s",
              n=feitas, e=len(erros), lista="\n".join(erros[:8])),
            'warning', sticky=True)

    @api.model
    def _completar_faturas_pendentes(self, account=None):
        """A nota que chegou DEPOIS alcança o pedido que já foi despachado.

        Par da política 'com ou sem nota': o pedido entrou, a logística talvez
        até já tenha validado a entrega, e a fatura ficou devendo. Quando o
        sync arquiva o XML é aqui que a dívida se paga — a fatura nasce do
        painel, carimba a nota nas transferências (inclusive as concluídas: o
        _carimba_nota_na_movimentacao não filtra estado) e registra o
        recebimento. Idempotente: quem já tem fatura não entra no filtro.

        O invalidate+modified não é firula: xml_status é compute ARMAZENADO e
        o painel chega por escrita em OUTRO modelo — sem recomputar, o estado
        gravado mente 'sem_xml' com o documento ali do lado (os 172 pedidos
        de 21/08/2026).
        """
        dominio = [('sale_order_id', '!=', False),
                   ('invoice_id', '=', False),
                   ('id_nota_fiscal', '!=', False),
                   ('id_nota_fiscal', '!=', '0')]
        if account is not None:
            dominio.append(('account_id', '=', account.id))
        completadas = 0
        for pedido in self.search(dominio):
            pedido.invalidate_recordset(['nfe_panel_id', 'xml_status'])
            pedido.modified(['id_nota_fiscal'])
            if pedido.xml_status != 'arquivado':
                continue
            pedido._carimbar_canal_na_nota()
            try:
                with self.env.cr.savepoint():
                    if pedido._create_invoice():
                        completadas += 1
            except Exception as exc:  # noqa: BLE001 — um pedido não trava o sync
                _logger.info("Olist pedido %s: fatura ainda não pôde nascer "
                             "(%s)", pedido.numero, exc)
        if completadas:
            _logger.info("Olist: %s fatura(s) completada(s) por nota que "
                         "chegou depois do despacho.", completadas)
        return completadas

    def _carimbar_canal_na_nota(self):
        """O canal de venda do pedido vai para a nota fiscal dele.

        O espelho carimbava o canal no pedido de venda e na fatura, e nunca no
        painel da NFe -- e é o painel que o Painel de Vendas lê ("Notas sem
        pedido", "Vendido com nota, por canal"). Em 06/09/2026, no `dev`, 257
        das 286 notas ligadas a um pedido do Olist com canal estavam sem canal
        nenhum, agrupadas num "Nenhum" que parecia mau uso e era só um campo
        que ninguém escrevia.

        Só escreve onde está vazio: canal já posto na nota -- pela pessoa, ou
        pelo padrão do parceiro que o `liber_nfe_xml` aplica ao ler o XML -- é
        decisão, e não se reescreve (a mesma regra do pedido, ver
        `test_mapping_does_not_overwrite_a_channel_set_by_hand`).
        """
        carimbadas = self.env['nfe.xml.panel']
        for pedido in self:
            painel = pedido.nfe_panel_id
            if pedido.team_id and painel and not painel.team_id:
                painel.team_id = pedido.team_id
                carimbadas |= painel
        return carimbadas

    def _create_invoice(self):
        """A fatura nasce do XML, não do pedido — e a diferença é o ponto.

        O XML é o que a SEFAZ autorizou: é a verdade fiscal. Montar a fatura a
        partir do pedido do Odoo arriscaria um documento contábil dizendo o que
        o documento fiscal não diz (o Olist pode ter emitido com outro valor,
        frete ou desconto), e ninguém perceberia. Nascendo do XML, os dois
        batem por construção.

        Ela também não EMITE nada. Quando chega aqui a nota já está autorizada;
        o que se faz é registrar no razão um fato fiscal consumado.
        """
        self.ensure_one()
        if self.invoice_id:
            return False
        if self.e_bonificacao:
            # A nota do livro dado existe e é de REMESSA, não de venda. Deixar
            # esta função montá-la produziria exatamente o documento que se
            # está consertando: fatura de venda de mercadoria que ninguém
            # comprou. Quem monta a nota da bonificação é a ponte.
            raise UserError(_(
                "Pedido %s é bonificação: a nota dele é de remessa e nasce na "
                "ficha B000, não aqui.", self.numero or self.olist_id))
        painel = self.nfe_panel_id
        if not painel:
            raise UserError(_(
                "sem XML arquivado — traga a nota antes (a fatura sai dela, "
                "não do pedido)"))
        if not painel.panel_items:
            # Painel arquivado e ainda não lido (o parse é do cron do
            # liber_nfe_xml). Lê agora em vez de mandar a pessoa esperar a
            # madrugada para poder faturar.
            painel.action_import_xml_file()
            painel.invalidate_recordset(['panel_items'])
        if not painel.panel_items:
            raise UserError(_(
                "o XML foi arquivado mas não produziu itens — abra a NFe e "
                "veja o motivo da leitura ter falhado"))
        sem_produto = painel.panel_items.filtered(lambda i: not i.ks_product_id)
        if sem_produto:
            raise UserError(_(
                "itens do XML sem produto no Odoo: %s",
                ", ".join(i.ks_product_barcode or i.ks_product_name or '?'
                          for i in sem_produto)))

        parceiro = painel.partner_id or self.partner_id
        if not parceiro:
            raise UserError(_("o XML não resolveu o cliente"))

        fatura = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': parceiro.id,
            'company_id': self.company_id.id,
            'invoice_date': painel.file_create_date or self.data_pedido,
            'invoice_origin': (self.sale_order_id.name
                               or _("Olist #%s", self.numero or self.olist_id)),
            'ref': _("NFe %s", painel.danfe_no or painel.key or ''),
            'team_id': self.team_id.id or False,
            'nfe_key': painel.key or False,
            'invoice_line_ids': [(0, 0, vals) for vals
                                 in self._linhas_de_fatura(painel.panel_items)],
        })
        self.invoice_id = fatura
        self._carimbar_canal_na_nota()
        # Antes de lançar: a posição fiscal é o que classifica a nota na
        # contabilidade, e depois do action_post não se muda mais.
        self._carimbar_posicao_fiscal(fatura)
        # O painel é o eDoc: é nele que a nota mora, e é por ele que se chega
        # ao XML a partir da fatura (o compute da chave faz o caminho de volta).
        if not painel.invoice_id:
            painel.invoice_id = fatura
        if self.account_id.invoice_auto_post:
            fatura.action_post()
            self._registra_recebimento(fatura)
        self._carimba_nota_na_movimentacao(fatura)
        self._anexa_xml_na_fatura(fatura)
        _logger.info("Olist pedido %s -> fatura %s (nota %s)",
                     self.numero, fatura.name, painel.danfe_no or painel.key)
        return True

    @staticmethod
    def _isbn_do_produto(produto):
        """O código que identifica o livro, venha ele de onde vier.

        `default_code` primeiro porque é o que o XML traz em `cProd`; o
        `barcode` é a segunda chance. Vazio conta como ausente -- string em
        branco casando com string em branco juntaria livros que não têm nada a
        ver um com o outro.
        """
        if not produto:
            return False
        return (produto.default_code or '').strip() or (produto.barcode or '').strip() or False

    def _linha_do_pedido_para(self, item, usadas, produto=None):
        """Qual linha do pedido esta linha da nota está pagando.

        Duas passagens, nesta ordem. Primeiro pelo produto, que é a resposta
        exata. Depois pelo ISBN, que é a resposta certa quando o produto da
        nota e o do pedido são REGISTROS DIFERENTES DO MESMO LIVRO.

        Por que isso acontece. A fatura nasce do XML, e quem resolve o produto
        do XML é o `liber_nfe_xml`, procurando por `cProd`/`cEAN`. Quando essa
        procura não acha (a regra de multi-empresa esconde o produto da outra
        empresa, e a nota da Olist vem com `cEAN` = "SEM GTIN"), ele CRIA um
        produto ali mesmo -- e nasce um registro cujo nome é o próprio ISBN,
        sem código de barras e sem empresa. No dev de 01/09/2026 eram 163
        desses, 136 com gêmeo real do mesmo ISBN.

        O pedido carrega o livro de verdade; a nota carrega o gêmeo. Casando só
        por `product_id`, nada casa: a nota nasce solta, `qty_invoiced` fica
        zero e o pedido do marketplace mora para sempre em "A faturar", com a
        nota emitida, autorizada e paga do outro lado. Eram 58 pedidos no prod.

        `usadas` guarda as linhas já reivindicadas por outro item DESTA MESMA
        nota. Sem isso, dois itens do mesmo livro amarram os dois na primeira
        linha do pedido: ela fica com o dobro faturado (saldo negativo) e a
        segunda com zero. As duas pontas erradas, e as duas mantendo o pedido
        na fila.
        """
        self.ensure_one()
        # `produto` e o livro JA RESOLVIDO por `_produto_do_item` -- que pode
        # ter corrigido um registro-lixo consultando o espelho. Casar pelo
        # `item.ks_product_id` cru desfaria esse conserto na hora de amarrar.
        if produto is None:
            produto = item.ks_product_id
        linhas = self.sale_order_id.order_line.filtered(
            lambda l: not l.display_type and l.id not in usadas)
        exata = linhas.filtered(lambda l: l.product_id == produto)
        if exata:
            return exata[0]
        isbn = self._isbn_do_produto(produto)
        if isbn:
            por_isbn = linhas.filtered(
                lambda l: self._isbn_do_produto(l.product_id) == isbn)
            if por_isbn:
                return por_isbn[0]
        # Terceira chance: o NOME. Quando a nota traz o ISBN antigo e a ficha
        # só conhece o novo, produto e ISBN falham os dois -- mas "Rosacea" na
        # nota é o começo de "Rosácea (Orides Fontela; Ieda Sallum)" no
        # pedido, e o preço e a quantidade confirmam.
        preco = item.ks_price or 0.0
        mesma_conta = lambda l: (abs(l.price_unit - preco) <= 0.011
                                 and l.product_uom_qty == item.ks_product_qty)
        alvo = self._so_letras_e_numeros(item.ks_product_name)
        if alvo:
            por_nome = linhas.filtered(
                lambda l: self._so_letras_e_numeros(
                    l.product_id.name or l.name).startswith(alvo) and mesma_conta(l))
            if por_nome:
                return por_nome[0]
        # Quarta e última: a candidata ÚNICA -- e só quando a nota NÃO SABE
        # que livro é (produto-fantasma de ISBN ou de CFOP, ou nenhum). O
        # catálogo do Olist tem erro de digitação ("QUASIDEAIS" por
        # "QUASIDEIAS"), nome nenhum casa; mas se o pedido só tem UMA linha
        # livre com este preço e esta quantidade, é ela. Nota com livro de
        # verdade que não está no pedido continua solta: amarrar no que
        # estivesse à mão seria dizer que o pedido faturou o que não faturou.
        if not produto or self._e_produto_lixo(produto):
            unica = linhas.filtered(mesma_conta)
            if len(unica) == 1:
                return unica
        return self.env['sale.order.line']

    def _linhas_de_fatura(self, itens):
        """As linhas da fatura, cada uma amarrada à linha do PEDIDO que paga.

        Sem `sale_line_ids` a fatura fica solta: o comercial abre o S e vê
        "Faturado: 0" com a nota emitida e paga do outro lado. É esse vínculo
        que faz o smart button de Faturas aparecer no pedido e as quantidades
        faturadas baterem.

        Precisa ser em lote, e não item a item, porque o casamento tem memória:
        ver `_linha_do_pedido_para`.
        """
        self.ensure_one()
        usadas = set()
        linhas = []
        for item in itens:
            produto = self._produto_do_item(item)
            preco, desconto = self._preco_e_desconto(item)
            vals = {
                'product_id': produto.id,
                'name': item.ks_product_name or produto.display_name,
                'quantity': item.ks_product_qty,
                'price_unit': preco,
                'discount': desconto,
            }
            linha_pedido = self._linha_do_pedido_para(item, usadas, produto)
            if linha_pedido:
                usadas.add(linha_pedido.id)
                vals['sale_line_ids'] = [(6, 0, linha_pedido.ids)]
            linhas.append(vals)
        return linhas

    @staticmethod
    def _preco_e_desconto(item):
        """O preço da linha da nota, COM o desconto que a nota declara.

        O parse do XML (`liber_nfe_xml.update_panel_items`) já guarda os três
        números: `ks_price` é o vUnCom (bruto), `discount_item` é o vDesc
        dividido pela quantidade (desconto POR UNIDADE) e `net_price` é o
        líquido por unidade. Esta função só estava jogando os dois últimos
        fora: gravava `discount: 0.0` fixo e o preço bruto.

        O resultado era fatura acima do que a nota diz. No prod de 05/09/2026
        eram 288 itens e R$ 3.074,67 de desconto descartado -- e o pedido
        ficava para sempre "a faturar", porque nem o valor batia.

        O desconto vai em PORCENTAGEM porque é assim que a casa lê a linha
        (ver `desconto-visivel-na-linha`) e é de `line.discount` que a nota de
        remessa tira o vDesc. Mas porcentagem arredonda, e nota fiscal não
        pode fechar por aproximação: quando a conta não reproduz o líquido ao
        centavo, grava-se o líquido direto e o desconto some. Melhor perder a
        leitura comercial do que o centavo.
        """
        bruto = item.ks_price or 0.0
        liquido = item.net_price or 0.0
        if not bruto or not liquido or liquido >= bruto:
            return bruto, 0.0
        percentual = (bruto - liquido) / bruto * 100.0
        qtd = item.ks_product_qty or 0.0
        confere = round(bruto * qtd * (1 - percentual / 100.0), 2)
        if confere == round(liquido * qtd, 2):
            return bruto, percentual
        return liquido, 0.0

    def _produto_do_item(self, item):
        """Qual livro é este item da nota, quando o XML não soube dizer.

        A nota que o Olist emite vem com `cEAN` = "SEM GTIN" e, quando o livro
        não tem código interno lá, com `cProd` = o próprio CFOP. O leitor de
        XML tomou "CFOP5102" por código de produto e CRIOU um produto com esse
        código -- e todas as notas seguintes com o mesmo `cProd` casaram com
        ele. No prod de 05/09/2026 eram dois registros (`CFOP5102` e
        `CFOP6102`, ambos chamados "Os cantos do homem-sombra") em 50 linhas
        de fatura e zero linhas de pedido.

        O estrago é maior que o elo perdido: a fatura sai com o livro errado.

        O espelho do Olist sabe a resposta -- ele casou o item pelo ISBN que o
        Olist manda, e acertou. Então quando o produto do XML é um desses
        registros-lixo, pergunta-se ao espelho, casando pelo NOME: o `xProd`
        da nota e a `descricao` do Olist são o mesmo texto, a menos de
        pontuação (um usa hífen, o outro travessão). Dos 61 itens presos no
        lixo, 57 se resolvem assim.

        Não achando, devolve o que veio: quem barra é a checagem de "itens sem
        produto" lá em cima, e barrar é melhor que emitir errado.
        """
        produto = item.ks_product_id
        if not self._e_produto_lixo(produto):
            return produto
        alvo = self._so_letras_e_numeros(item.ks_product_name)
        if not alvo:
            return produto
        for linha in self.line_ids:
            if linha.product_id and self._so_letras_e_numeros(linha.descricao) == alvo:
                return linha.product_id
        return produto

    @staticmethod
    def _e_produto_lixo(produto):
        """Produto cujo código é um CFOP não é produto: é campo lido errado.

        E produto cujo NOME é o próprio ISBN, sem código de barras, também não
        é livro: é o registro que o leitor de XML criou quando não achou o
        `cProd` da nota -- a nota do Olist traz o ISBN ANTIGO do livro (978-85-...), e a ficha de verdade só conhece o novo
        (978-65-5159...). No prod de 06/09/2026 eram 161 desses, 22 em uso em
        fatura, e 119 pedidos de marketplace presos em "A faturar" por causa
        deles: a fatura apontava o fantasma, o pedido apontava o livro.
        """
        if not produto:
            return False
        codigo = (produto.default_code or '').strip()
        if re.fullmatch(r'CFOP\d{4}', codigo, re.I):
            return True
        return (bool(re.fullmatch(r'\d{13}', codigo))
                and (produto.name or '').strip() == codigo
                and not (produto.barcode or '').strip())

    @staticmethod
    def _sem_acento(texto):
        """"Rosácea" e "Rosacea" são o mesmo livro: a nota sai sem acento."""
        import unicodedata
        return ''.join(c for c in unicodedata.normalize('NFKD', texto or '')
                       if not unicodedata.combining(c))

    @classmethod
    def _so_letras_e_numeros(cls, texto):
        """Chave de comparação de nome: só letra e número, tudo maiúsculo.

        O XML escreve "QUASIDEAIS - CONVERSAS..." com hífen e o Olist com
        travessão; um tem dois espaços onde o outro tem um; a nota sai sem
        acento ("Rosacea") e o pedido com ("Rosácea"). Nenhuma dessas
        diferenças muda o livro -- e sem tirar o acento ANTES de filtrar as
        letras, o "Á" sumia e "ROSCEA" não casava com "ROSACEA"."""
        return re.sub(r'[^A-Za-z0-9]', '', cls._sem_acento(texto)).upper()

    def _carimba_nota_na_movimentacao(self, fatura):
        """Leva a nota para a transferência, que é a tela da logística.

        `stock.picking.nfe_move_id` é o campo que o liber_nfe_picking já usa —
        dele saem o filtro "Com nota" da lista e o menu de impressão. Sem
        carimbar, a logística conclui a movimentação e não tem por onde chegar
        à nota que já existe.

        Guardado por existência do campo: o liber_olist não depende do
        liber_nfe_picking, e quem não o tiver instalado simplesmente não ganha
        o carimbo.
        """
        self.ensure_one()
        pickings = self.sale_order_id.picking_ids
        if not pickings or 'nfe_move_id' not in pickings._fields:
            return False
        marcadas = 0
        for picking in pickings.filtered(lambda p: not p.nfe_move_id):
            picking.nfe_move_id = fatura
            # O XML vai junto: dentro do corte a entrega nasce ANTES da
            # fatura (a importação confirma primeiro), então o gancho da
            # confirmação não tinha o que pendurar — é aqui que o documento
            # alcança a caixa que a logística vai separar.
            picking._liber_olist_anexar_xml(self.nfe_panel_id)
            marcadas += 1
        return marcadas

    def _anexa_xml_na_fatura(self, fatura):
        """Pendura o XML na própria fatura.

        A chave de acesso já liga a fatura ao painel, mas ligação é caminho e
        arquivo é posse: quem abre a fatura para conferir quer o documento no
        clipe, não uma viagem até outra tela. O contador, o comercial e a
        auditoria pedem o arquivo — e pedem dele.
        """
        self.ensure_one()
        painel = self.nfe_panel_id
        if not painel or not painel.file:
            return False
        Anexo = self.env['ir.attachment']
        nome = painel.file_name or ("nfe-%s.xml" % (painel.danfe_no or painel.id))
        if Anexo.search_count([('res_model', '=', 'account.move'),
                               ('res_id', '=', fatura.id),
                               ('name', '=', nome)]):
            return False
        Anexo.create({
            'name': nome,
            'datas': painel.file,
            'res_model': 'account.move',
            'res_id': fatura.id,
            'mimetype': 'application/xml',
        })
        return True

    def _registra_recebimento(self, fatura):
        """O dinheiro já entrou no marketplace: a fatura nasce recebida.

        O financeiro não deve ver como "a receber" um valor que o comprador já
        pagou ao Olist. O recebimento é lançado no DIÁRIO configurado na conta
        — e é por isso que ele deve ser um diário próprio do marketplace, e não
        a conta bancária: o dinheiro está com o Olist, não no banco, até o
        repasse cair. Reconciliar esse diário contra o repasse é o passo
        seguinte, e é onde as taxas aparecem.

        Sem diário configurado, não se lança nada: inventar por onde o dinheiro
        entrou seria pior do que deixar o título em aberto.
        """
        self.ensure_one()
        diario = self.account_id.payment_journal_id
        if not diario or fatura.state != 'posted':
            return False
        registro = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=fatura.ids,
        ).create({
            'journal_id': diario.id,
            'amount': fatura.amount_total,
            'payment_date': fatura.invoice_date or fields.Date.today(),
            'communication': fatura.ref or fatura.name,
        })
        registro.action_create_payments()
        _logger.info("Olist: recebimento de %s lançado em %s",
                     fatura.name, diario.name)
        return True

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_("Este pedido ainda não tem fatura."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
        }

    def action_stamp_tracking(self):
        """Carimba o rastreio nas entregas dos pedidos escolhidos.

        Separado da importação porque o rastreio chega DEPOIS: o pedido entra
        no dia da venda e o pacote só ganha código quando sai. Sem uma ação
        própria, o número ficaria eternamente parado no espelho, e alguém
        teria de reimportar o pedido para levá-lo adiante.
        """
        marcadas = sum(pedido._carimba_rastreio() or 0 for pedido in self)
        sem_pedido = len(self.filtered(lambda p: not p.sale_order_id))
        if not sem_pedido:
            return False
        return self._notificacao(
            _("Carimbo parcial"),
            _("%(m)s entrega(s) atualizadas. %(n)s pedido(s) ainda não foram "
              "importados para o Odoo.", m=marcadas, n=sem_pedido),
            'warning', sticky=True)

    # ------------------------------------------------------------------
    @staticmethod
    def _notificacao(titulo, mensagem, tipo, sticky=False, recarregar=False):
        """Notificação SEM recarregamento de página — e a história importa.

        O cliente web recarrega o registro sozinho depois de qualquer botão
        (`view_button_hook.js`: onClose -> reload do registro), com ou sem
        notificação no retorno. O que ele NÃO faz sozinho é recarregar a
        página -- e foi o `next: reload` posto aqui em 17/08 (para consertar
        o "Ler detalhe" que parecia morto) que virou o freeze: página inteira
        recarregada para devolver a pessoa ao mesmo lugar.

        `recarregar` ficou na assinatura por compatibilidade e é ignorado.
        """
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': titulo, 'message': mensagem,
                       'type': tipo, 'sticky': sticky},
        }

    def action_open_sale_order(self):
        self.ensure_one()
        if not self.sale_order_id:
            raise UserError(_("Este pedido ainda não foi importado."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.sale_order_id.id,
            'view_mode': 'form',
        }

    def action_open_nfe(self):
        self.ensure_one()
        if not self.nfe_panel_id:
            raise UserError(_("Nenhuma NFe deste pedido entrou ainda."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'nfe.xml.panel',
            'res_id': self.nfe_panel_id.id,
            'view_mode': 'form',
        }


class OlistOrderLine(models.Model):
    """Um item do pedido, como o Olist o descreve."""
    _name = 'olist.order.line'
    _description = "Item do espelho de pedido do Olist"
    _order = 'id'

    order_id = fields.Many2one('olist.order', required=True, ondelete='cascade',
                               index=True)
    codigo = fields.Char("Código (ISBN)", index=True)
    descricao = fields.Char("Descrição")
    quantidade = fields.Float("Qtd", digits='Product Unit of Measure')
    valor_unitario = fields.Float("Valor unitário")
    olist_produto_id = fields.Char("ID do produto no Olist")
    product_id = fields.Many2one('product.product', string="Produto no Odoo",
                                 index='btree_not_null')
    product_manual = fields.Boolean(
        "Casado à mão", readonly=True, copy=False,
        help="Alguém escolheu este produto na tela, e não o casamento "
             "automático por ISBN. Serve para a releitura do detalhe não "
             "desfazer o trabalho: o espelho reescreve o que o Olist diz, "
             "mas não a nossa interpretação de qual livro é esse.")

    def write(self, vals):
        """Escolher o produto na tela marca a linha como casada à mão.

        A marca não é enfeite: `_sincroniza_linhas` APAGA e recria os itens a
        cada leitura de detalhe, porque o espelho reflete e não acumula. Sem
        saber o que foi escolhido a dedo, a próxima leitura devolveria o
        pedido ao estado travado e o trabalho do comercial evaporaria sem
        aviso — o mesmo erro que já mordeu o casamento do catálogo.

        A releitura escreve com `olist_sync` no contexto, e aí a marca não se
        move: o automático não se promove a manual.
        """
        if 'product_id' in vals and not self.env.context.get('olist_sync'):
            vals = dict(vals, product_manual=bool(vals.get('product_id')))
        return super().write(vals)
    mirror_id = fields.Many2one(
        'olist.product', string="Linha do catálogo", index='btree_not_null',
        ondelete='set null',
        help="A linha do espelho de catálogo a que este item pertence. É por "
             "ela que a tela de casamento sabe o que cada livro vendeu — e "
             "portanto o que vale a pena casar primeiro.")
    # A linha segue o pedido no arquivamento: sem isto, o Relatório (que é
    # feito de linhas) continuaria somando as vendas do histórico ignorado.
    active = fields.Boolean(related='order_id.active', store=True)
    order_situacao = fields.Char(related='order_id.situacao', store=True)
    order_data = fields.Date(related='order_id.data_pedido', store=True)
    # As medidas do Relatório: a linha é quem sabe livro e quantidade — o
    # pedido só sabe o total (com frete). Valor aqui é mercadoria, sem frete.
    canal = fields.Char(related='order_id.canal', store=True,
                        string="Canal no Olist")
    # Quem comprou, na linha (11/11/2026): o clique na barra do gráfico abre
    # a lista das linhas, e a pergunta ali é "quem levou o quê". O Olist dá o
    # nome no pedido; a linha o carrega para poder AGRUPAR por ele. É o nome
    # como o Olist escreveu, não o contato do Odoo: o `partner_id` só existe
    # depois do despacho, e o Relatório mostra a venda antes disso.
    cliente = fields.Char(related='order_id.cliente_nome', store=True,
                          string="Cliente", index=True)
    # A categoria da ficha (selo, coleção), para o Relatório agrupar por ela
    # (dono, 11/11/2026). Vem do produto CASADO: linha sem produto — ISBN que
    # não casou — cai em "Nenhum", e esse grupo é o tamanho do casamento que
    # falta fazer, não um erro do relatório.
    categoria_id = fields.Many2one(
        related='product_id.categ_id', store=True, index='btree_not_null',
        string="Categoria do produto")
    valor_total = fields.Float(
        "Valor bruto", compute='_compute_valores', store=True,
        help="Quantidade × valor unitário da linha, antes do desconto — "
             "mercadoria, sem o frete do pedido.")
    valor_desconto = fields.Float(
        "Desconto", compute='_compute_valores', store=True,
        help="A parte desta linha no desconto do pedido. O Olist dá o "
             "desconto no pedido inteiro e não diz de qual livro ele saiu, "
             "então ele é RATEADO pelo peso de cada linha no bruto: somado "
             "por dia, canal ou mês o número é exato; livro a livro é a "
             "melhor aproximação que o dado permite.")
    valor_liquido = fields.Float(
        "Valor líquido", compute='_compute_valores', store=True,
        help="Bruto menos o desconto: o faturamento de mercadoria que este "
             "livro produziu. Não é o dinheiro que cai na conta — o frete "
             "que o comprador pagou e a comissão que o Olist retém no "
             "repasse ficam de fora dos dois lados.")
    valor_frete = fields.Float(
        "Frete", compute='_compute_valores', store=True,
        help="A parte desta linha no frete que o comprador pagou. Como o "
             "desconto, o Olist dá o frete no pedido inteiro: ele é RATEADO "
             "pelo peso de cada linha no bruto, exato somado por dia, canal "
             "ou mês. Frete grátis (o canal manda frete e desconto iguais, "
             "que se anulam) conta zero. Não entra no Valor líquido.")
    valor_pago = fields.Float(
        "Total pago", compute='_compute_valores', store=True,
        help="Valor líquido mais frete: o que o comprador pagou por esta "
             "linha. Somado por pedido, é o total do pedido no Olist "
             "(conferido no prod em 19/12/2026: 2.420 pedidos, todos "
             "batendo). Ainda não desconta a comissão do canal.")
    desconto_pct = fields.Float(
        "% de desconto", compute='_compute_valores', store=True,
        aggregator='avg', digits=(16, 2),
        help="Desconto ÷ Valor bruto, em %. Num grupo do Relatório (dia, "
             "canal, livro) NÃO é a média das linhas: é o desconto do grupo "
             "sobre o bruto do grupo, recalculado na leitura agrupada. Uma "
             "média simples daria a um pedido de R$ 20 o peso de um de "
             "R$ 500.")

    @api.depends('quantidade', 'valor_unitario', 'order_id.valor_desconto',
                 'order_id.valor_frete', 'order_id.line_ids.quantidade',
                 'order_id.line_ids.valor_unitario')
    def _compute_valores(self):
        for linha in self:
            bruto = (linha.quantidade or 0.0) * (linha.valor_unitario or 0.0)
            linha.valor_total = bruto
            # O rateio precisa do bruto do PEDIDO inteiro. Sem ele (pedido de
            # valor zero, brinde integral), não há proporção a calcular e o
            # desconto fica onde está: fora da linha. Dividir por zero seria
            # trocar um número aproximado por uma exceção no meio do import.
            total = sum((l.quantidade or 0.0) * (l.valor_unitario or 0.0)
                        for l in linha.order_id.line_ids)
            # Só o que saiu do preço dos livros: o frete grátis que o canal
            # manda como desconto não é desconto de mercadoria.
            desconto_pedido = linha.order_id._desconto_de_mercadoria()
            linha.valor_desconto = (
                desconto_pedido * bruto / total if total else 0.0)
            linha.valor_liquido = bruto - linha.valor_desconto
            # O frete rateia do mesmo jeito. Sem bruto (brinde integral) ele
            # se divide igual entre as linhas: ao contrário do desconto, um
            # brinde pode ter frete pago, e o total do dia tem de fechar.
            frete_pedido = linha.order_id._frete_cobrado()
            n_linhas = len(linha.order_id.line_ids)
            linha.valor_frete = (
                frete_pedido * bruto / total if total
                else frete_pedido / n_linhas if n_linhas else 0.0)
            linha.valor_pago = linha.valor_liquido + linha.valor_frete
            linha.desconto_pct = (
                100.0 * linha.valor_desconto / bruto if bruto else 0.0)

    # --- % de desconto ponderado nos grupos (19/12/2026) --------------------
    # O pivô e o gráfico pedem `desconto_pct:avg`, e o SQL devolveria a média
    # simples das linhas. A leitura agrupada passa a pedir também a soma do
    # desconto e do bruto e troca a média pela razão das somas. É o caminho
    # que o próprio web client prevê (`computeReportMeasures`: "a model with
    # an overridden read_group"). O contexto marca a chamada já tratada, porque
    # `_read_grouping_sets` chama a si mesmo em alguns agrupamentos.
    _PCT = 'desconto_pct'
    _PCT_SOMAS = ('valor_desconto:sum', 'valor_total:sum')

    def _pct_preparar(self, aggregates):
        if self.env.context.get('olist_pct_ponderado'):
            return None
        aggregates = list(aggregates or ())
        alvo = [i for i, a in enumerate(aggregates)
                if a.split(':')[0] == self._PCT]
        if not alvo:
            return None
        return aggregates + list(self._PCT_SOMAS), alvo

    @staticmethod
    def _pct_linhas(linhas, n_groupby, alvo):
        saida = []
        for linha in linhas:
            linha = list(linha)
            desconto, bruto = linha[-2] or 0.0, linha[-1] or 0.0
            for i in alvo:
                linha[n_groupby + i] = 100.0 * desconto / bruto if bruto else 0.0
            saida.append(tuple(linha[:-2]))
        return saida

    def _read_group(self, domain, groupby=(), aggregates=(), having=(),
                    offset=0, limit=None, order=None):
        prep = self._pct_preparar(aggregates)
        if not prep:
            return super()._read_group(domain, groupby, aggregates, having,
                                       offset, limit, order)
        aggs, alvo = prep
        linhas = super(OlistOrderLine, self.with_context(
            olist_pct_ponderado=True))._read_group(
                domain, groupby, aggs, having, offset, limit, order)
        return self._pct_linhas(linhas, len(groupby), alvo)

    def _read_grouping_sets(self, domain, grouping_sets, aggregates=(),
                            order=None):
        prep = self._pct_preparar(aggregates)
        if not prep:
            return super()._read_grouping_sets(domain, grouping_sets,
                                               aggregates, order)
        aggs, alvo = prep
        conjuntos = super(OlistOrderLine, self.with_context(
            olist_pct_ponderado=True))._read_grouping_sets(
                domain, grouping_sets, aggs, order)
        return [self._pct_linhas(linhas, len(gs), alvo)
                for linhas, gs in zip(conjuntos, grouping_sets)]

    # O mesmo 34 do relatório da Amazon: cabe numa coluna de pivô sem empurrar
    # a tabela para fora da tela, e ainda deixa reconhecer o livro.
    SHORT_TITLE = 34

    livro = fields.Char(
        "Livro", compute='_compute_livro', store=True, index=True,
        help="O rótulo curto do Relatório: ISBN · título cortado. O nome "
             "completo da ficha carrega autores e editora entre parênteses — "
             "num pivô isso vira uma linha que atravessa a tela.")

    @api.depends('codigo', 'descricao', 'product_id.name')
    def _compute_livro(self):
        """ISBN na frente, título cortado atrás — o padrão da Amazon Vendor.

        O ISBN não é capricho: dois títulos de coleção cortados no mesmo
        ponto virariam o MESMO rótulo, o pivô somaria os dois numa linha só e
        o número sairia errado sem nada na tela denunciando. Com o ISBN na
        frente, cada linha é única mesmo quando o texto colide. O corte no
        ' (' tira os autores/editora que a casa embute no nome da ficha.
        """
        for linha in self:
            nome = (linha.product_id.name or linha.descricao or '?')
            nome = nome.split(' (')[0].strip()
            if len(nome) > linha.SHORT_TITLE:
                nome = nome[:linha.SHORT_TITLE - 1].rstrip() + '…'
            codigo = re.sub(r'\D', '', linha.codigo or '') or '—'
            linha.livro = '%s · %s' % (codigo, nome)

    def _sale_line_vals(self):
        self.ensure_one()
        return {
            'product_id': self.product_id.id,
            'product_uom_qty': self.quantidade,
            'price_unit': self.valor_unitario,
            # Explícito mesmo quando é zero: sem ele, o núcleo põe o desconto
            # da lista de preços do parceiro, que o Olist não deu.
            'discount': self.order_id._percentual_de_desconto(),
            'name': self.descricao or self.product_id.display_name,
        }
