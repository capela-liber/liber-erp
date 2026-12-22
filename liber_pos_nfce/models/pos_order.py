# -*- coding: utf-8 -*-
"""A venda do balcão vira NFC-e na hora em que é paga.

O gancho é `_process_saved_order`, que o núcleo chama quando o pedido do
balcão chega ao servidor já pago. A emissão acontece ali, dentro da mesma
sincronização, porque a NFC-e é síncrona: a SEFAZ responde na mesma
requisição, e o cupom tem de existir no momento da entrega (CAT 127/2015,
art. 4º).

O QUE NUNCA SE FAZ É PERDER A VENDA POR CAUSA DA NOTA. Falha da Focus, da
rede ou do cadastro fica registrada no pedido (`nfce_status`), e o pedido
segue gravado. A reemissão é pelo botão ou pelo agendamento, e reusa a mesma
referência -- a Focus devolve o cupom que já existe em vez de emitir outro.
"""
import base64
import logging
import re
from datetime import datetime, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.liber_nfe_focus.models.focus_client import (
    FocusError, FocusNotFound, FocusValidationError)

from . import nfce_payload
from .focus_nfce_client import (
    FocusNfceClient, STATUS_AUTORIZADO, STATUS_CANCELADO, STATUS_ERRO)

_logger = logging.getLogger(__name__)

FUSO_PADRAO = 'America/Sao_Paulo'
PRAZO_CANCELAMENTO = timedelta(minutes=30)

STATUS = [
    ('nao_emitida', 'Não emitida'),
    ('falha_envio', 'Falha no envio'),
    ('autorizado', 'Autorizada'),
    ('erro_autorizacao', 'Rejeitada pela SEFAZ'),
    ('denegado', 'Denegada'),
    ('cancelado', 'Cancelada'),
]


class PosOrder(models.Model):
    _inherit = 'pos.order'

    nfce_status = fields.Selection(
        STATUS, string='NFC-e', default='nao_emitida', copy=False,
        readonly=True, tracking=True, index=True)
    nfce_ref = fields.Char(string='Referência Focus (NFC-e)', copy=False,
                           readonly=True, index='btree_not_null')
    nfce_ambiente = fields.Selection(
        [('homologacao', 'Homologação'), ('producao', 'Produção')],
        string='Ambiente da NFC-e', copy=False, readonly=True)
    nfce_mensagem = fields.Text(string='Mensagem da SEFAZ', copy=False,
                                readonly=True)
    nfce_numero = fields.Char(string='Número da NFC-e', copy=False, readonly=True)
    nfce_serie = fields.Char(string='Série da NFC-e', copy=False, readonly=True)
    nfce_chave = fields.Char(string='Chave da NFC-e', size=44, copy=False,
                             readonly=True, index='btree_not_null')
    nfce_protocolo = fields.Char(string='Protocolo da NFC-e', copy=False,
                                 readonly=True)
    nfce_qrcode_url = fields.Char(string='QR Code (URL)', copy=False,
                                  readonly=True)
    nfce_url_consulta = fields.Char(string='Consulta pela chave', copy=False,
                                    readonly=True)
    nfce_danfe_url = fields.Char(string='DANFC-e', copy=False, readonly=True)
    nfce_contingencia = fields.Boolean(
        string='Em contingência', copy=False, readonly=True,
        help="A Focus emitiu offline porque a SEFAZ não respondeu. O cupom vale "
             "e a transmissão é feita por ela quando a SEFAZ voltar.")
    nfce_emitida_em = fields.Datetime(string='NFC-e emitida em', copy=False,
                                      readonly=True)
    nfce_pode_cancelar = fields.Boolean(compute='_compute_nfce_pode_cancelar')

    @api.depends('nfce_status', 'nfce_emitida_em')
    def _compute_nfce_pode_cancelar(self):
        agora = fields.Datetime.now()
        for order in self:
            order.nfce_pode_cancelar = bool(
                order.nfce_status == 'autorizado' and order.nfce_emitida_em
                and agora - order.nfce_emitida_em <= PRAZO_CANCELAMENTO)

    # ------------------------------------------------------------------
    # o gancho do balcão
    # ------------------------------------------------------------------
    @api.model
    def _nfce_limpar_do_balcao(self, orders):
        """Os campos da NFC-e são do servidor, nunca do balcão.

        O PDV do 19 carrega o pedido com TODOS os campos e os devolve todos na
        sincronização -- os da NFC-e inclusive, como `false`. Sem este corte, o
        pedido nascia com o status vazio em vez de 'Não emitida' (e o gancho
        não emitia), e uma ressincronização do mesmo pedido apagaria a chave
        de um cupom já autorizado. Achado pelo tour do recibo, 19/11/2026.
        """
        for order in orders or []:
            for campo in [c for c in order if c.startswith('nfce_')]:
                del order[campo]
        return orders

    @api.model
    def sync_from_ui(self, orders):
        return super().sync_from_ui(self._nfce_limpar_do_balcao(orders))

    def _process_saved_order(self, draft):
        resultado = super()._process_saved_order(draft)
        if not draft and self._nfce_deve_emitir():
            self._nfce_emitir_sem_derrubar_a_venda()
        return resultado

    def _nfce_deve_emitir(self):
        """Venda paga, de caixa com NFC-e, que não vai virar NF-e 55.

        Pedido marcado para fatura sai com a nota da fatura (NF-e 55): emitir
        cupom também seria documentar a mesma venda duas vezes. Devolução
        (total negativo) não tem cupom -- a NFC-e não serve para entrada.
        """
        self.ensure_one()
        return bool(
            self.config_id.nfce_enabled
            and self.state in ('paid', 'done')
            and not self.to_invoice
            and self.currency_id.compare_amounts(self.amount_total, 0) > 0
            and (self.nfce_status or 'nao_emitida') in (
                'nao_emitida', 'falha_envio', 'erro_autorizacao'))

    def _nfce_emitir_sem_derrubar_a_venda(self):
        """Emite; o que der errado vira status, nunca exceção para o balcão."""
        self.ensure_one()
        try:
            self._nfce_emitir()
        except (UserError, FocusError, ValueError) as exc:
            mensagem = getattr(exc, 'message', None) or str(exc)
            _logger.warning("NFC-e de %s não saiu: %s", self.name, mensagem)
            self.write({'nfce_status': 'falha_envio', 'nfce_mensagem': mensagem})
            self.message_post(body=_("NFC-e não emitida: %s", mensagem))

    # ------------------------------------------------------------------
    # montagem
    # ------------------------------------------------------------------
    def _nfce_operacao(self):
        self.ensure_one()
        operacao = (self.config_id.nfce_operacao_id
                    or self.company_id.focus_operacao_padrao_id)
        if not operacao:
            raise UserError(_(
                "O caixa %s não tem operação de NFC-e e a empresa não tem "
                "operação padrão.", self.config_id.display_name))
        return operacao

    def _nfce_linhas(self):
        """(linhas que vendem, desconto global a ratear).

        A linha negativa é o desconto global do `pos_discount`, que a NFC-e
        não aceita como item. O valor dela vira desconto rateado.
        """
        self.ensure_one()
        vendem = self.lines.filtered(
            lambda l: l.qty > 0 and self.currency_id.compare_amounts(
                l.price_subtotal_incl, 0) > 0)
        negativas = self.lines - vendem
        desconto = -sum(negativas.mapped('price_subtotal_incl'))
        return vendem, max(desconto, 0.0)

    def _nfce_item(self, line, indice, operacao, fiscal):
        company = self.company_id
        produto = line.product_id
        ncm = produto.product_tmpl_id._focus_ncm(company) or company.focus_ncm_padrao
        if not ncm:
            raise UserError(_(
                "O produto '%s' não tem NCM e a empresa não tem NCM padrão.",
                produto.display_name))
        gtin = (produto.barcode or '').strip() or None
        interno = (produto.default_code or '').strip()
        if interno in ('', '0', '/', '-'):
            interno = None
        moeda = self.currency_id
        bruto = moeda.round(line.qty * line.price_unit)
        item = {
            'codigo': gtin or interno or str(produto.id),
            'codigo_barras_comercial': gtin,
            'codigo_barras_tributavel': gtin,
            'descricao': line.full_product_name or produto.display_name,
            'ncm': ncm,
            'cfop': operacao.cfop_para('interna'),
            'unidade': line.product_uom_id._nfe_sigla(),
            'quantidade': line.qty,
            'valor_unitario': line.price_unit,
            'valor_bruto': bruto,
            'icms_origem': int(produto.nfe_origem or '0'),
            'icms_situacao_tributaria': fiscal.get('cst_icms'),
            'codigo_beneficio_fiscal': (
                produto.product_tmpl_id.nfe_codigo_beneficio_fiscal
                or fiscal.get('cbenef')),
            'ibs_cbs_situacao_tributaria': (
                produto.product_tmpl_id.nfe_ibs_cbs_cst
                or fiscal.get('ibs_cbs_cst')),
            'ibs_cbs_classificacao_tributaria': (
                produto.product_tmpl_id.nfe_ibs_cbs_classificacao
                or fiscal.get('ibs_cbs_classificacao')),
        }
        # O desconto da linha é a diferença até o que o balcão cobrou -- a
        # mesma regra da NF-e, que faz o líquido do cupom bater com a venda.
        desconto = moeda.round(bruto - line.price_subtotal_incl)
        if moeda.compare_amounts(desconto, 0.0) > 0:
            item['valor_desconto'] = desconto
        return item

    def _nfce_pagamentos(self):
        """O que entrou no caixa, por forma, com o troco abatido do dinheiro."""
        self.ensure_one()
        Metodo = self.env['pos.payment.method']
        pagamentos = []
        for pagamento in self.payment_ids:
            pagamentos.append({
                'forma': Metodo._nfce_forma_de(pagamento.payment_method_id),
                'valor': pagamento.amount,
            })
        # O troco é um pagamento negativo em dinheiro (`is_change`). Ele sai
        # do dinheiro recebido: o cupom declara o que FICOU no caixa.
        troco = -sum(p.amount for p in self.payment_ids if p.is_change)
        positivos = [p for p in pagamentos if p['valor'] > 0]
        for p in positivos:
            if troco <= 0:
                break
            if p['forma'] == nfce_payload.FORMA_DINHEIRO:
                abate = min(p['valor'], troco)
                p['valor'] -= abate
                troco -= abate
        return positivos

    def _nfce_destinatario(self):
        parceiro = self.partner_id
        if not parceiro or not parceiro.vat:
            return None
        return {'nome': parceiro.name, 'cpf': parceiro.vat}

    def _nfce_data_emissao(self):
        fuso = pytz.timezone(self.env.user.tz or FUSO_PADRAO)
        return datetime.now(fuso).replace(microsecond=0).isoformat()

    def _nfce_build_payload(self):
        self.ensure_one()
        company = self.company_id
        if not company.vat:
            raise UserError(_("A empresa %s não tem CNPJ.", company.display_name))
        operacao = self._nfce_operacao()
        fiscal = operacao._focus_fiscal(company)
        linhas, desconto = self._nfce_linhas()
        if not linhas:
            raise UserError(_("O pedido %s não tem item vendido.", self.name))
        itens = [self._nfce_item(l, i, operacao, fiscal)
                 for i, l in enumerate(linhas, start=1)]
        payload = nfce_payload.build_payload(
            nota={
                'data_emissao': self._nfce_data_emissao(),
                'natureza_operacao': fiscal.get('natureza_operacao'),
            },
            emitente={'cnpj': company.vat,
                      'regime_tributario': int(company.focus_regime_tributario or '3')},
            itens=itens,
            pagamentos=self._nfce_pagamentos(),
            desconto_global=desconto,
            destinatario=self._nfce_destinatario(),
            homologacao=company.sudo().focus_ambiente == 'homologacao',
        )
        faltando = nfce_payload.missing_fields(payload)
        if faltando:
            raise UserError(_(
                "Faltam dados para a NFC-e de %(pedido)s: %(campos)s",
                pedido=self.name, campos=', '.join(faltando)))
        return payload

    # ------------------------------------------------------------------
    # referência e cliente
    # ------------------------------------------------------------------
    def _nfce_build_ref(self):
        self.ensure_one()
        prefixo = (self.company_id.focus_ref_prefix or 'ODOO').strip()
        return '%s-NFCE-%s-%s' % (prefixo, self.company_id.id, self.id)

    def _nfce_ref_para_emissao(self):
        """A mesma regra da NF-e: repete a ref, exceto depois de rejeição.

        A Focus congela a referência na nota rejeitada e devolveria a recusa
        velha para sempre. Depois de `erro_autorizacao` a ref avança com -R2,
        -R3... Uma falha de rede, ao contrário, repete a MESMA ref: se a Focus
        chegou a autorizar, é ela que volta, e não um segundo cupom.
        """
        self.ensure_one()
        ref = self.nfce_ref or self._nfce_build_ref()
        if self.nfce_status != 'erro_autorizacao':
            return ref
        casado = re.match(r'^(.*)-R(\d+)$', ref)
        if casado:
            return '%s-R%d' % (casado.group(1), int(casado.group(2)) + 1)
        return '%s-R2' % ref

    def _nfce_client(self, ambiente=None):
        """Cliente da NFC-e no ambiente pedido (o da empresa, se nenhum).

        O token é o mesmo da NF-e: a Focus emite os dois modelos pela mesma
        credencial do emitente.
        """
        self.ensure_one()
        company = self.company_id.sudo()
        ambiente = ambiente or company.focus_ambiente
        token = (company.focus_token_producao if ambiente == 'producao'
                 else company.focus_token_homologacao)
        if not token:
            raise UserError(_(
                "A empresa %(empresa)s não tem token da Focus para %(amb)s.",
                empresa=company.display_name, amb=ambiente))
        return FocusNfceClient(token, ambiente=ambiente)

    # ------------------------------------------------------------------
    # ações
    # ------------------------------------------------------------------
    def _nfce_emitir(self):
        self.ensure_one()
        if self.nfce_status == 'autorizado':
            raise UserError(_("%s já tem NFC-e autorizada.", self.name))
        payload = self._nfce_build_payload()
        ref = self._nfce_ref_para_emissao()
        ambiente = self.company_id.sudo().focus_ambiente
        self.write({'nfce_ref': ref, 'nfce_ambiente': ambiente})
        try:
            resposta = self._nfce_client(ambiente).emitir_nfce(ref, payload)
        except FocusValidationError as exc:
            # Barrada pela Focus antes da SEFAZ (schema, CSC não configurado).
            # A ref não foi consumida: a próxima tentativa usa a mesma.
            raise UserError(_("Focus recusou a NFC-e: %s", exc.message)) from exc
        self._nfce_aplicar_resposta(resposta)
        return resposta

    def action_nfce_emitir(self):
        for order in self:
            if order.state not in ('paid', 'done'):
                raise UserError(_("%s ainda não está pago.", order.name))
            order._nfce_emitir()
        return True

    def action_nfce_consultar(self):
        for order in self:
            if not order.nfce_ref:
                raise UserError(_("%s não foi enviada à Focus.", order.name))
            try:
                resposta = order._nfce_client(order.nfce_ambiente).consultar_nfce(
                    order.nfce_ref)
            except FocusNotFound:
                order.write({'nfce_status': 'falha_envio', 'nfce_mensagem': _(
                    "A Focus não conhece a referência %s: o cupom não chegou "
                    "a ser emitido.", order.nfce_ref)})
                continue
            except FocusError as exc:
                raise UserError(_("Focus: %s", exc.message)) from exc
            order._nfce_aplicar_resposta(resposta)
        return True

    def action_nfce_cancelar(self):
        self.ensure_one()
        if not self.nfce_pode_cancelar:
            raise UserError(_(
                "Só se cancela NFC-e autorizada, e até 30 minutos depois da "
                "emissão. Passado o prazo, o caminho é a NF-e de entrada."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Cancelar NFC-e'),
            'res_model': 'liber.pos.nfce.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    def action_nfce_abrir_danfe(self):
        self.ensure_one()
        url = self.nfce_danfe_url
        if not url:
            raise UserError(_("%s não tem DANFC-e.", self.name))
        if not url.startswith('http'):
            url = self._nfce_client(self.nfce_ambiente).base_url + url
        return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}

    # ------------------------------------------------------------------
    # resposta
    # ------------------------------------------------------------------
    def _nfce_aplicar_resposta(self, resposta):
        self.ensure_one()
        if not isinstance(resposta, dict):
            return
        status_anterior = self.nfce_status
        status = resposta.get('status') or STATUS_ERRO
        if status not in dict(STATUS):
            # `erro_cancelamento` e afins: a nota continua no que era.
            self.write({'nfce_mensagem': resposta.get('mensagem_sefaz')
                        or resposta.get('mensagem') or status})
            return
        valores = {
            'nfce_status': status,
            'nfce_mensagem': (resposta.get('mensagem_sefaz')
                              or resposta.get('mensagem') or False),
            'nfce_contingencia': bool(resposta.get('contingencia_offline')
                                      and not resposta.get(
                                          'contingencia_offline_efetivada')),
        }
        for origem, destino in (('numero', 'nfce_numero'), ('serie', 'nfce_serie'),
                                ('protocolo', 'nfce_protocolo'),
                                ('qrcode_url', 'nfce_qrcode_url'),
                                ('url_consulta_nf', 'nfce_url_consulta'),
                                ('caminho_danfe', 'nfce_danfe_url')):
            if resposta.get(origem):
                valores[destino] = str(resposta[origem])
        chave = re.sub(r'\D', '', resposta.get('chave_nfe') or '')
        if len(chave) == 44 and status in (STATUS_AUTORIZADO, STATUS_CANCELADO):
            valores['nfce_chave'] = chave
        if status == STATUS_AUTORIZADO and not self.nfce_emitida_em:
            valores['nfce_emitida_em'] = fields.Datetime.now()
        self.write(valores)

        if status != status_anterior:
            self.message_post(body=_(
                "NFC-e: %(status)s. %(msg)s",
                status=dict(STATUS)[status], msg=valores['nfce_mensagem'] or ''))
        if status in (STATUS_AUTORIZADO, STATUS_CANCELADO):
            self._nfce_guardar_xml(resposta)

    def _nfce_guardar_xml(self, resposta):
        """O XML vai anexo ao pedido: é ele que o contador pede, não o PDF.

        Falha no download não desfaz a autorização -- a nota existe na SEFAZ
        de qualquer jeito, e o XML se baixa de novo pela consulta.

        O mesmo XML segue para o painel de notas (`_nfce_registrar_no_painel`):
        anexo no pedido é arquivo, e é no painel que a casa conta o que
        faturou.
        """
        caminhos = [('caminho_xml_nota_fiscal', 'NFCe-%s.xml'),
                    ('caminho_xml_cancelamento', 'NFCe-%s-cancelamento.xml')]
        Anexo = self.env['ir.attachment'].sudo()
        xmls = {}
        for campo, molde in caminhos:
            caminho = resposta.get(campo)
            if not caminho:
                continue
            nome = molde % (self.nfce_chave or self.nfce_ref)
            anexo = Anexo.search([('res_model', '=', 'pos.order'),
                                  ('res_id', '=', self.id), ('name', '=', nome)],
                                 limit=1)
            if anexo:
                xmls[campo] = anexo.raw
                continue
            try:
                conteudo = self._nfce_client(self.nfce_ambiente).baixar(caminho)
            except (FocusError, UserError) as exc:
                _logger.warning("XML da NFC-e de %s não baixou: %s", self.name, exc)
                continue
            if conteudo:
                Anexo.create({
                    'name': nome, 'res_model': 'pos.order', 'res_id': self.id,
                    'datas': base64.b64encode(conteudo),
                    'mimetype': 'application/xml',
                })
                xmls[campo] = conteudo
        self._nfce_registrar_no_painel(
            xmls.get('caminho_xml_nota_fiscal'),
            xmls.get('caminho_xml_cancelamento'))

    def _nfce_registrar_no_painel(self, xml_nota=None, xml_cancelamento=None):
        """Entrega a NFC-e ao painel de notas, como a NF-e já faz.

        A feira que vende pelo caixa com cupom fiscal tem de aparecer no
        faturamento da casa: o painel de Vendas soma nota pelo painel de XML,
        e o cupom ficava só anexado ao pedido.

        Três decisões:
          - só PRODUÇÃO. Cupom de homologação não é venda, e no cupom não há
            o nome de destinatário imposto pela SEFAZ por onde o painel
            reconhece a nota de teste;
          - a linha nasce `imported`: quem lê itens, CFOP e valores é o cron
            do painel. O balcão não espera por isso;
          - falha aqui NÃO derruba a venda nem a autorização. O cupom existe
            na SEFAZ; o painel se completa na próxima consulta.
        """
        self.ensure_one()
        chave = self.nfce_chave
        if not chave or self.nfce_ambiente != 'producao':
            return self.env['nfe.xml.panel']
        Painel = self.env['nfe.xml.panel'].sudo()
        painel = Painel.search([('key', '=', chave)], limit=1)
        try:
            with self.env.cr.savepoint():
                if xml_nota:
                    valores = {
                        'file': base64.b64encode(xml_nota),
                        'file_name': '%s-nfce.xml' % chave,
                        'company_id': self.company_id.id,
                        'pos_order_id': self.id,
                        'team_id': self._nfce_canal_de_vendas().id,
                        # Os três campos que dizem que a nota é da casa -- ver
                        # `_focus_registrar_no_painel`, em liber_nfe_focus.
                        'source': 'focus',
                        'system_generated': True,
                        'xml_type': 'internal',
                    }
                    if painel:
                        painel.write(valores)
                    else:
                        painel = Painel.create(
                            dict(valores, key=chave, status='imported'))
                if xml_cancelamento:
                    Painel.register_cancellation_event(
                        xml_cancelamento,
                        file_name='%s-cancelamento.xml' % chave,
                        company_id=self.company_id.id)
        except Exception:  # noqa: BLE001 -- o painel nunca derruba o balcão
            _logger.exception(
                "NFC-e %s (%s) não entrou no painel de notas", chave, self.name)
        return painel

    def _nfce_canal_de_vendas(self):
        """O canal de vendas da venda, se o caixa tiver um.

        O campo é do `pos_sale` (núcleo), que este módulo não exige: sem ele,
        a nota entra no painel sem canal, como qualquer nota sem canal.
        """
        self.ensure_one()
        if 'crm_team_id' in self._fields:
            return self.crm_team_id
        return self.env['crm.team']

    # ------------------------------------------------------------------
    @api.model
    def _cron_nfce_reenviar(self, limite=50, commit=True):
        """Reenvia o que falhou por rede ou cadastro nas últimas 24 horas.

        Rejeição da SEFAZ (`erro_autorizacao`) não entra: ela diz que o cupom
        está errado, e reenviar o mesmo cupom só repete a recusa. Isso é para
        alguém olhar.
        """
        desde = fields.Datetime.now() - timedelta(hours=24)
        pedidos = self.search([
            ('nfce_status', '=', 'falha_envio'),
            ('config_id.nfce_enabled', '=', True),
            ('date_order', '>=', desde),
        ], limit=limite, order='date_order')
        for pedido in pedidos:
            pedido._nfce_emitir_sem_derrubar_a_venda()
            # Um commit por cupom: o que a SEFAZ autorizou não pode se perder
            # porque o pedido seguinte estourou.
            if commit:
                self.env.cr.commit()
