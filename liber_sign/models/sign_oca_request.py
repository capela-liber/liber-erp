# -*- coding: utf-8 -*-
"""Um arquivo final: o documento assinado com o certificado nas últimas páginas.

O `sign_oca` gera o "Certificado de Assinatura" (signatários, hash encadeado,
log de acessos com IP) apenas quando alguém o imprime, e não o guarda. Nada
fica no contrato. Aqui (11/12/2026), quando o último signatário assina:

- nasce UM arquivo: o PDF assinado com o certificado acrescentado no fim;
- ele é anexado ao pedido de assinatura e, se o pedido aponta para um
  registro (`record_ref`, ex.: o contrato), a esse registro, com nota no
  chatter de cada um;
- é o único anexo do e-mail final da OCA ("cópia do documento assinado", se
  ligado nas Configurações).

O PDF assinado sem o certificado continua no campo `data` do pedido. É dele o
hash impresso no certificado (o arquivo final, com páginas a mais, tem outro).
"""
import base64
import os

from odoo import SUPERUSER_ID, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import merge_pdf


class SignOcaRequest(models.Model):
    _inherit = 'sign.oca.request'

    liber_final_document_id = fields.Many2one(
        'ir.attachment', string='Signed document with certificate',
        readonly=True, copy=False, ondelete='set null')

    # Gancho: o upstream chama action_send_signed_request no FIM de
    # action_sign, depois do log "sign" e do hash de inalterabilidade do
    # último signatário. O _check_signed roda antes disso, e um certificado
    # gerado lá sairia sem a última assinatura.
    #
    # O corpo do envio é copiado do sign_oca 19.0 (6080baa) com três
    # diferenças: o anexo é o arquivo final (assinado + certificado) no lugar
    # do PDF assinado; o envio sai como OdooBot; e o autor é quem criou o
    # pedido. Defeito do upstream: quem assina pelo portal é o usuário
    # público, e o mail.thread do 19 descarta, para usuário não interno, todo
    # anexo que não é dele (_process_attachments_for_post). A "cópia do
    # documento assinado" saía SEM o PDF sempre que a última assinatura vinha
    # pelo link. Se a OCA mudar este método, rever aqui (VENDORADOS.md).
    def action_send_signed_request(self):
        self.ensure_one()
        if self.state == '2_signed' and not self.liber_final_document_id:
            self._liber_build_final_document()
        if (self.state != '2_signed'
                or not self.env.company.sign_oca_send_sign_request_copy):
            return
        attachments = self.sudo().liber_final_document_id
        Thread = self.env['mail.thread'].with_user(SUPERUSER_ID)
        for signer in self.signer_ids:
            Thread.message_notify(
                author_id=self.create_uid.partner_id.id,
                body=self.env._(
                    "%(name)s (%(email)s) has sent the signed document.",
                    name=self.create_uid.name,
                    email=self.create_uid.email,
                ),
                partner_ids=signer.partner_id.ids,
                subject=self.env._("Signed document"),
                subtype_id=self.env.ref('mail.mt_comment').id,
                mail_auto_delete=False,
                attachment_ids=attachments.ids,
            )

    def action_liber_final_document(self):
        """Botão do formulário: para pedidos assinados antes deste módulo."""
        for request in self:
            if request.state != '2_signed':
                raise UserError(self.env._(
                    "The final file is only generated once every signer has "
                    "signed (request: %(name)s).", name=request.name))
            if not request.liber_final_document_id:
                request._liber_build_final_document()
        return True

    def _liber_render_certificate(self):
        """O certificado em PDF de verdade, mesmo sob --test-enable.

        Em modo de teste o core devolve HTML para poupar o wkhtmltopdf; aqui o
        PDF é a matéria-prima da junção, então a renderização é forçada.
        """
        self.ensure_one()
        lang = self.user_id.lang or self.create_uid.lang
        Report = self.env['ir.actions.report'].sudo().with_context(
            lang=lang, force_report_rendering=True)
        content, _kind = Report._render_qweb_pdf(
            'sign_oca.action_report_signature_certificate', self.ids)
        return content

    def _liber_build_final_document(self):
        """Junta o PDF assinado e o certificado e anexa ao pedido e ao registro.

        Roda como OdooBot, e não só sudo: quem dispara é o signatário no
        portal (usuário público), e o message_post descarta anexos quando o
        usuário da sessão não é interno.
        """
        self.ensure_one()
        lang = self.user_id.lang or self.create_uid.lang
        request = self.with_user(SUPERUSER_ID).with_context(lang=lang)
        signed = base64.b64decode(request.data)
        final = merge_pdf([signed, request._liber_render_certificate()])

        base = os.path.splitext(request.filename or request.name)[0]
        name = request.env._("%(name)s - signed.pdf", name=base)
        Attachment = self.env['ir.attachment'].sudo()
        author = self.env.ref('base.partner_root').id

        document = Attachment.create({
            'name': name, 'raw': final, 'mimetype': 'application/pdf',
            'res_model': request._name, 'res_id': request.id,
        })
        request.liber_final_document_id = document
        request.message_post(
            body=request.env._(
                "Signed document with signature certificate attached."),
            attachment_ids=document.ids, author_id=author)

        record = request.record_ref
        if not record or not record.exists():
            return document
        record = record.with_user(SUPERUSER_ID)
        copy = Attachment.create({
            'name': name, 'raw': final, 'mimetype': 'application/pdf',
            'res_model': record._name, 'res_id': record.id,
        })
        if hasattr(record, 'message_post'):
            record.message_post(
                body=request.env._(
                    "Signed document with signature certificate attached "
                    "(signature request: %(name)s).", name=request.name),
                attachment_ids=copy.ids, author_id=author)
        return document
