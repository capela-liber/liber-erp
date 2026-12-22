# -*- coding: utf-8 -*-
"""A NFS-e na fatura de serviço.

O ciclo é o da NF-e, em dois tempos: emitir põe a nota na fila da prefeitura
(processando), e a autorização chega numa consulta -- do botão ou do cron.

Tudo aqui mora em campos `nfse_*`, separados dos `focus_*` da NF-e, por uma
razão que vale escrever: o `liber_nfe_xml` amarra fatura, XML e painel pela
chave de acesso de 44 dígitos (`nfe_key`), e a NFS-e NÃO TEM chave de acesso.
Uma NFS-e que preenchesse `nfe_key`, ou que entregasse o XML ao painel, apareceria
lá como NF-e recebida. Por isso: nada de `nfe_key`, nada de painel, e o XML
anexado à fatura (o cron do painel não varre anexo de fatura) com nome
`NFSe-<número>.xml`, que não casa com o filtro `nfe.xml` dele.
"""
import base64
import logging

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.liber_nfe_focus.models.focus_client import (
    FocusError, FocusNotFound,
)

from . import nfse_payload

_logger = logging.getLogger(__name__)

STATUS_NFSE = [
    ('nao_enviado', 'Não enviada'),
    ('processando_autorizacao', 'Processando'),
    ('autorizado', 'Autorizada'),
    ('erro_autorizacao', 'Rejeitada'),
    ('cancelado', 'Cancelada'),
]
EM_ANDAMENTO = ('processando_autorizacao',)
TRAVADOS = ('processando_autorizacao', 'autorizado', 'cancelado')


class AccountMove(models.Model):
    _inherit = 'account.move'

    nfse_eh_servico = fields.Boolean(
        string='Fatura de serviço', compute='_compute_nfse_eh_servico',
        help="Todas as linhas de produto são serviços: a nota é NFS-e, não "
             "NF-e. Livro digital não conta: é serviço só no estoque.")
    nfse_status = fields.Selection(
        STATUS_NFSE, string='Status da NFS-e', default='nao_enviado',
        copy=False, tracking=True)
    nfse_ambiente = fields.Selection(
        [('homologacao', 'Homologação'), ('producao', 'Produção')],
        string='Ambiente da NFS-e', copy=False, readonly=True,
        help="Onde a nota foi enviada. Carimbado na emissão.")
    nfse_ref = fields.Char(string='Referência NFS-e (Focus)', copy=False,
                           readonly=True)
    nfse_numero = fields.Char(string='Número da NFS-e', copy=False, readonly=True)
    nfse_codigo_verificacao = fields.Char(string='Código de verificação',
                                          copy=False, readonly=True)
    nfse_data_emissao = fields.Char(string='Emitida em', copy=False, readonly=True)
    nfse_url = fields.Char(string='Consulta na prefeitura', copy=False,
                           readonly=True)
    nfse_mensagem = fields.Text(string='Mensagem da prefeitura', copy=False,
                                readonly=True)
    nfse_discriminacao = fields.Text(
        string='Discriminação do serviço', copy=False,
        help="O texto que vai na nota. Vazio, sai montado das linhas da fatura.")
    nfse_iss_retido = fields.Boolean(
        string='ISS retido pelo tomador', copy=False,
        help="Marque quando o cliente recolhe o ISS (retenção na fonte).")
    nfse_valor_ir = fields.Monetary(string='IR retido', copy=False)
    nfse_valor_csll = fields.Monetary(string='CSLL retida', copy=False)
    nfse_valor_pis = fields.Monetary(string='PIS retido', copy=False)
    nfse_valor_cofins = fields.Monetary(string='COFINS retida', copy=False)
    nfse_valor_inss = fields.Monetary(string='INSS retido', copy=False)
    nfse_valor_liquido = fields.Monetary(
        string='Líquido da NFS-e', compute='_compute_nfse_valor_liquido',
        help="Valor do serviço menos as retenções informadas.")

    # ------------------------------------------------------------------
    @api.depends('invoice_line_ids.product_id.type', 'invoice_line_ids.display_type')
    def _compute_nfse_eh_servico(self):
        for move in self:
            linhas = move._nfse_linhas()
            move.nfse_eh_servico = bool(linhas) and all(
                l.product_id.product_tmpl_id._nfse_e_servico() for l in linhas)

    @api.depends('amount_untaxed', 'nfse_valor_ir', 'nfse_valor_csll',
                 'nfse_valor_pis', 'nfse_valor_cofins', 'nfse_valor_inss',
                 'nfse_iss_retido', 'invoice_line_ids.product_id')
    def _compute_nfse_valor_liquido(self):
        for move in self:
            servico = move._nfse_valores_servico()
            move.nfse_valor_liquido = float(nfse_payload.valor_liquido(servico))

    def _nfse_linhas(self):
        self.ensure_one()
        return self.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product' and l.product_id)

    # ------------------------------------------------------------------
    # montagem
    # ------------------------------------------------------------------
    def _nfse_codigos_servico(self):
        """Os códigos do serviço da nota — do produto, ou o padrão da empresa.

        Devolve {'item_lista_servico', 'aliquota', 'codigo_nbs',
        'ibs_cbs_classificacao_tributaria', 'codigo_indicador_operacao'}.

        Uma NFS-e de São Paulo tem UM serviço: um código da prefeitura, um NBS,
        uma classificação. Fatura que mistura dois precisa virar duas notas;
        mandar uma só declararia o serviço errado para parte do valor.
        """
        self.ensure_one()
        empresa = self.company_id
        rotulos = {'item_lista_servico': _("códigos de serviço"),
                   'codigo_nbs': _("códigos NBS"),
                   'ibs_cbs_classificacao_tributaria': _("classificações IBS/CBS")}
        vistos = {chave: set() for chave in rotulos}
        aliquotas = set()
        for linha in self._nfse_linhas():
            produto = linha.product_id.product_tmpl_id.with_company(empresa)
            vistos['item_lista_servico'].add(
                produto.nfse_item_lista_servico or empresa.nfse_item_lista_servico or '')
            vistos['codigo_nbs'].add(
                produto.nfse_codigo_nbs or empresa.nfse_codigo_nbs or '')
            vistos['ibs_cbs_classificacao_tributaria'].add(
                produto.nfse_ibs_cbs_classificacao
                or empresa.nfse_ibs_cbs_classificacao or '')
            aliquotas.add(produto.nfse_aliquota or empresa.nfse_aliquota or 0.0)
        codigos = {}
        for chave, valores in vistos.items():
            valores.discard('')
            if len(valores) > 1:
                raise UserError(_(
                    "A fatura mistura serviços com %(o_que)s diferentes (%(v)s). "
                    "Uma NFS-e leva um só: separe em uma fatura por serviço.",
                    o_que=rotulos[chave], v=', '.join(sorted(valores))))
            codigos[chave] = valores.pop() if valores else ''
        codigos['aliquota'] = max(aliquotas or {0.0})
        codigos['codigo_indicador_operacao'] = (
            empresa.nfse_codigo_indicador_operacao or '')
        return codigos

    def _nfse_discriminacao_padrao(self):
        self.ensure_one()
        partes = []
        for linha in self._nfse_linhas():
            texto = (linha.name or linha.product_id.display_name or '').strip()
            if linha.quantity and linha.quantity != 1:
                texto = '%s x %s' % (
                    ('%g' % linha.quantity).replace('.', ','), texto)
            partes.append(texto)
        if self.ref:
            partes.append(_('Referência: %s', self.ref))
        return '\n'.join(partes)

    def _nfse_valores_servico(self):
        self.ensure_one()
        try:
            codigos = self._nfse_codigos_servico()
        except UserError:
            codigos = {}
        return {
            'valor_servicos': self.amount_untaxed,
            'iss_retido': self.nfse_iss_retido,
            'item_lista_servico': codigos.get('item_lista_servico', ''),
            'aliquota': codigos.get('aliquota') or None,
            'codigo_nbs': codigos.get('codigo_nbs', ''),
            'ibs_cbs_classificacao_tributaria': codigos.get(
                'ibs_cbs_classificacao_tributaria', ''),
            'codigo_indicador_operacao': codigos.get('codigo_indicador_operacao', ''),
            'discriminacao': self.nfse_discriminacao or self._nfse_discriminacao_padrao(),
            'valor_ir': self.nfse_valor_ir,
            'valor_csll': self.nfse_valor_csll,
            'valor_pis': self.nfse_valor_pis,
            'valor_cofins': self.nfse_valor_cofins,
            'valor_inss': self.nfse_valor_inss,
        }

    def _nfse_prestador(self):
        empresa = self.company_id
        return {
            'cnpj': empresa.vat or empresa.partner_id.vat,
            'inscricao_municipal': empresa.nfse_inscricao_municipal,
            'codigo_municipio': empresa.nfse_codigo_municipio,
        }

    def _nfse_tomador(self):
        cliente = self.partner_id.commercial_partner_id
        endereco = cliente._nfe_endereco()
        return {
            'vat': cliente.vat,
            'razao_social': cliente.legal_name or cliente.name,
            'email': self.partner_id.email or cliente.email,
            'telefone': cliente.phone,
            'inscricao_municipal': cliente.nfse_inscricao_municipal,
            'endereco': {
                'logradouro': endereco.get('logradouro'),
                'numero': endereco.get('numero'),
                'complemento': cliente.street2,
                'bairro': endereco.get('bairro'),
                'codigo_municipio': cliente._nfse_codigo_municipio_efetivo(),
                'uf': cliente.state_id.code,
                'cep': cliente.zip,
            },
        }

    def _nfse_data_emissao(self):
        """Agora, no fuso de São Paulo, em ISO com offset."""
        agora = fields.Datetime.now().replace(tzinfo=pytz.utc)
        return agora.astimezone(pytz.timezone('America/Sao_Paulo')).isoformat(
            timespec='seconds')

    def _nfse_build_payload(self):
        self.ensure_one()
        prestador = self._nfse_prestador()
        tomador = self._nfse_tomador()
        servico = self._nfse_valores_servico()
        self._nfse_codigos_servico()  # levanta o erro de códigos misturados
        faltas = nfse_payload.missing_fields(prestador, tomador, servico)
        if faltas:
            raise UserError(_(
                "A NFS-e não pode ser enviada. Falta:\n- %s",
                '\n- '.join(faltas)))
        empresa = self.company_id
        return nfse_payload.build_payload(
            prestador, tomador, servico, self._nfse_data_emissao(),
            optante_simples_nacional=empresa._nfse_optante_simples(),
            regime_especial_tributacao=empresa.nfse_regime_especial)

    def _nfse_ref_para_emissao(self):
        """A ref da Focus. Nova só depois de rejeição (sufixo -R2, -R3...).

        Repetir sem rejeição reusa a ref, e a Focus devolve a nota que já
        existe em vez de emitir outra: é a proteção contra duplicata quando o
        POST cai por timeout.
        """
        self.ensure_one()
        prefixo = self.company_id.focus_ref_prefix or 'EDLAB'
        base = '%s-%s-NFSE-%s' % (prefixo, self.company_id.id, self.id)
        if not self.nfse_ref:
            return base
        if self.nfse_status != 'erro_autorizacao':
            return self.nfse_ref
        sufixo = self.nfse_ref.rsplit('-R', 1)
        n = int(sufixo[1]) + 1 if len(sufixo) == 2 and sufixo[1].isdigit() else 2
        return '%s-R%s' % (base, n)

    # ------------------------------------------------------------------
    # verbos
    # ------------------------------------------------------------------
    def _nfse_conferir_emissao(self):
        self.ensure_one()
        if self.move_type != 'out_invoice':
            raise UserError(_("NFS-e só se emite de fatura de cliente."))
        if self.state != 'posted':
            raise UserError(_("Confirme a fatura antes de emitir a NFS-e."))
        if not self.nfse_eh_servico:
            raise UserError(_(
                "A fatura tem linha que não é serviço. NFS-e é só para "
                "serviço; mercadoria sai em NF-e."))
        if self.nfse_status in TRAVADOS:
            raise UserError(_("Esta fatura já tem NFS-e (%s).",
                              dict(STATUS_NFSE)[self.nfse_status]))

    def action_nfse_emitir(self):
        for move in self:
            move._nfse_conferir_emissao()
            payload = move._nfse_build_payload()
            ref = move._nfse_ref_para_emissao()
            empresa = move.company_id
            ambiente = empresa.sudo().focus_ambiente
            try:
                resposta = empresa._nfse_client().emitir_nfse(ref, payload)
            except FocusError as exc:
                raise UserError(_("Focus NFe recusou a NFS-e:\n\n%s",
                                  exc.message)) from exc
            move.write({'nfse_ref': ref, 'nfse_ambiente': ambiente,
                        'nfse_mensagem': False})
            move._nfse_aplicar_resposta(resposta or {})
            if move.nfse_status == 'nao_enviado':
                move.nfse_status = 'processando_autorizacao'
            move.message_post(body=_(
                "NFS-e enviada à prefeitura (%(amb)s), referência %(ref)s.",
                amb=dict(self._fields['nfse_ambiente'].selection)[ambiente],
                ref=ref))
        return True

    def action_nfse_consultar(self):
        for move in self.filtered('nfse_ref'):
            try:
                resposta = move.company_id._nfse_client().consultar_nfse(
                    move.nfse_ref)
            except FocusNotFound:
                move.nfse_mensagem = _("A Focus não encontrou a referência %s.",
                                       move.nfse_ref)
                continue
            except FocusError as exc:
                raise UserError(_("Focus NFe: %s", exc.message)) from exc
            move._nfse_aplicar_resposta(resposta or {})
        return True

    def action_nfse_cancelar(self):
        self.ensure_one()
        if self.nfse_status != 'autorizado':
            raise UserError(_("Só se cancela NFS-e autorizada."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Cancelar NFS-e"),
            'res_model': 'nfse.focus.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }

    def _nfse_cancelar(self, justificativa):
        self.ensure_one()
        try:
            resposta = self.company_id._nfse_client().cancelar_nfse(
                self.nfse_ref, justificativa)
        except FocusError as exc:
            raise UserError(_("Focus NFe não cancelou a NFS-e:\n\n%s",
                              exc.message)) from exc
        if (resposta or {}).get('status') == 'cancelado':
            self.message_post(body=_("NFS-e cancelada: %s", justificativa))
            # A consulta traz o XML do cancelamento.
            self.action_nfse_consultar()
            if self.nfse_status != 'cancelado':
                self.nfse_status = 'cancelado'
        else:
            raise UserError(_("A prefeitura não cancelou a NFS-e: %s",
                              nfse_payload.mensagem_de_erros(resposta)
                              or resposta))
        return True

    # ------------------------------------------------------------------
    # resposta
    # ------------------------------------------------------------------
    def _nfse_aplicar_resposta(self, resposta):
        self.ensure_one()
        status = resposta.get('status')
        anterior = self.nfse_status
        if status not in dict(STATUS_NFSE):
            return
        vals = {'nfse_status': status}
        if status in ('autorizado', 'cancelado'):
            for campo, chave in (('nfse_numero', 'numero'),
                                 ('nfse_codigo_verificacao', 'codigo_verificacao'),
                                 ('nfse_data_emissao', 'data_emissao'),
                                 ('nfse_url', 'url')):
                if resposta.get(chave):
                    vals[campo] = str(resposta[chave])
            vals['nfse_mensagem'] = False
        elif status == 'erro_autorizacao':
            vals['nfse_mensagem'] = nfse_payload.mensagem_de_erros(resposta)
        self.write(vals)
        if status in ('autorizado', 'cancelado'):
            self._nfse_guardar_documentos(resposta)
        if status != anterior and status == 'autorizado':
            self.message_post(body=_(
                "NFS-e autorizada: número %(n)s, código de verificação %(c)s.",
                n=self.nfse_numero or '?', c=self.nfse_codigo_verificacao or '?'))
        elif status != anterior and status == 'erro_autorizacao':
            self.message_post(body=_("NFS-e rejeitada: %s", self.nfse_mensagem))

    def _nfse_nome_documento(self, sufixo):
        numero = self.nfse_numero or self.nfse_ref
        return 'NFSe-%s%s' % (numero, sufixo)

    def _nfse_guardar_documentos(self, resposta):
        """Anexa PDF e XML na FATURA (nunca no painel de XMLs da NF-e).

        Download que falha não derruba a consulta: o status já é fato, e o
        documento entra na próxima.
        """
        self.ensure_one()
        cliente = self.company_id._nfse_client()
        documentos = [
            (resposta.get('url_danfse'), '.pdf', 'application/pdf'),
            (resposta.get('caminho_xml_nota_fiscal'), '.xml', 'application/xml'),
        ]
        if resposta.get('status') == 'cancelado':
            documentos.append((resposta.get('caminho_xml_cancelamento'),
                               '-cancelamento.xml', 'application/xml'))
        Anexo = self.env['ir.attachment']
        for caminho, sufixo, mimetype in documentos:
            if not caminho:
                continue
            nome = self._nfse_nome_documento(sufixo)
            if Anexo.search_count([('res_model', '=', 'account.move'),
                                   ('res_id', '=', self.id),
                                   ('name', '=', nome)]):
                continue
            try:
                conteudo = cliente.baixar_documento(caminho)
            except FocusError as exc:
                _logger.warning("NFS-e %s: documento %s não baixou: %s",
                                self.nfse_ref, nome, exc)
                continue
            if not conteudo:
                continue
            Anexo.create({
                'name': nome, 'datas': base64.b64encode(conteudo),
                'mimetype': mimetype, 'res_model': 'account.move',
                'res_id': self.id,
            })

    # ------------------------------------------------------------------
    @api.model
    def _cron_nfse_consultar_pendentes(self, limite=100):
        pendentes = self.search([('nfse_status', 'in', EM_ANDAMENTO),
                                 ('nfse_ref', '!=', False)], limit=limite)
        for move in pendentes:
            try:
                move.action_nfse_consultar()
                self.env.cr.commit()
            except Exception:  # um travado não segura a fila
                self.env.cr.rollback()
                _logger.exception("NFS-e %s: consulta falhou", move.nfse_ref)
