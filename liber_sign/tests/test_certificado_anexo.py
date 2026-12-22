# -*- coding: utf-8 -*-
"""Um arquivo final: o documento assinado com o certificado no fim.

Ele vai para o pedido, para o contrato (record_ref) e é o único anexo do
e-mail final. O certificado é renderizado em PDF de verdade (wkhtmltopdf),
mesmo sob --test-enable, porque é a matéria-prima da junção.
"""
import base64
import hashlib
from io import BytesIO

from PyPDF2 import PdfFileReader

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import misc


@tagged('post_install', '-at_install')
class TestCertificadoAnexo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(misc.file_path('sign_oca/tests/empty.pdf'), 'rb') as f:
            cls.pdf = base64.b64encode(f.read())
        cls.role = cls.env.ref('sign_oca.sign_role_customer')
        cls.role_2 = cls.env['sign.oca.role'].create({'name': 'Editora'})
        cls.autor = cls.env['res.partner'].create(
            {'name': 'Autor Teste', 'email': 'autor@example.com'})
        cls.editora = cls.env['res.partner'].create(
            {'name': 'Editora Teste', 'email': 'editora@example.com'})
        # O "contrato": qualquer registro com chatter serve de record_ref.
        cls.contrato = cls.env['res.partner'].create({'name': 'Contrato X'})
        cls.public = cls.env.ref('base.public_user')

    def _pedido(self, signatarios, record=None):
        vals = {
            'name': 'Contrato de edição',
            'data': self.pdf,
            'filename': 'contrato.pdf',
            'signer_ids': [(0, 0, {'partner_id': p.id, 'role_id': r.id})
                           for p, r in signatarios],
        }
        if record:
            vals['record_ref'] = '%s,%s' % (record._name, record.id)
        pedido = self.env['sign.oca.request'].create(vals)
        for _p, role in signatarios:
            pedido.add_item({
                'field_id': self.env.ref('sign_oca.sign_field_name').id,
                'role_id': role.id, 'page': 1, 'position_x': 10,
                'position_y': 10, 'width': 10, 'height': 10,
                'required': True,
            })
        pedido.action_send()
        return pedido

    def _assinar(self, signer):
        # Como no portal: o usuário público, em sudo, pelo controller.
        signer = signer.with_user(self.public).sudo()
        items = {}
        for key, val in signer.get_info()['items'].items():
            if val['role_id'] == signer.role_id.id:
                items[key] = dict(val, value='Assinado')
        signer.action_sign(items)

    def _anexos(self, record):
        return self.env['ir.attachment'].search([
            ('res_model', '=', record._name), ('res_id', '=', record.id),
            ('res_field', '=', False)])

    def _anexos_no_chatter(self, record):
        return self.env['mail.message'].search([
            ('model', '=', record._name), ('res_id', '=', record.id),
        ]).attachment_ids

    @staticmethod
    def _paginas(raw):
        return PdfFileReader(BytesIO(raw), strict=False).getNumPages()

    def test_arquivo_final_e_o_assinado_seguido_do_certificado(self):
        pedido = self._pedido([(self.autor, self.role)], record=self.contrato)
        signer = pedido.signer_ids
        self._assinar(signer)
        self.assertEqual(pedido.state, '2_signed')

        final = pedido.liber_final_document_id
        self.assertTrue(final, 'o arquivo final não foi gerado')
        self.assertEqual(final.mimetype, 'application/pdf')
        self.assertTrue(final.name.startswith('contrato - '), final.name)
        self.assertTrue(final.name.endswith('.pdf'), final.name)
        assinado = base64.b64decode(pedido.data)
        n_assinado = self._paginas(assinado)
        self.assertGreater(self._paginas(final.raw), n_assinado,
                           'o certificado não foi acrescentado')

        # O hash impresso é o do PDF assinado SEM o certificado.
        self.assertEqual(pedido.current_hash,
                         hashlib.sha1(assinado).hexdigest())
        reader = PdfFileReader(BytesIO(final.raw), strict=False)
        texto = ''.join(reader.getPage(i).extractText()
                        for i in range(n_assinado, reader.getNumPages()))
        texto = texto.replace('\n', '')
        self.assertIn(pedido.current_hash, texto)
        self.assertIn(signer.inalterable_hash, texto)

    def test_contrato_recebe_um_arquivo_so(self):
        pedido = self._pedido([(self.autor, self.role)], record=self.contrato)
        self._assinar(pedido.signer_ids)
        final = pedido.liber_final_document_id

        self.assertEqual(self._anexos(pedido), final)
        self.assertIn(final, self._anexos_no_chatter(pedido))
        no_contrato = self._anexos(self.contrato)
        self.assertEqual(len(no_contrato), 1, no_contrato.mapped('name'))
        self.assertEqual(no_contrato.raw, final.raw)
        self.assertEqual(self._anexos_no_chatter(self.contrato), no_contrato)

    def test_sem_record_ref_anexa_so_ao_pedido(self):
        pedido = self._pedido([(self.autor, self.role)])
        self._assinar(pedido.signer_ids)
        self.assertEqual(self._anexos(pedido), pedido.liber_final_document_id)
        self.assertFalse(self._anexos(self.autor))

    def test_assinatura_parcial_nao_gera_e_a_final_gera_uma_vez(self):
        pedido = self._pedido([(self.autor, self.role),
                               (self.editora, self.role_2)],
                              record=self.contrato)
        primeiro, segundo = pedido.signer_ids
        self._assinar(primeiro)
        self.assertEqual(pedido.state, '0_sent')
        self.assertFalse(pedido.liber_final_document_id)
        self.assertFalse(self._anexos(self.contrato))

        self._assinar(segundo)
        final = pedido.liber_final_document_id
        self.assertTrue(final)
        # Chamar de novo (ex.: reenvio, botão) não duplica.
        pedido.action_send_signed_request()
        pedido.action_liber_final_document()
        self.assertEqual(pedido.liber_final_document_id, final)
        self.assertEqual(len(self._anexos(self.contrato)), 1)

    def test_email_final_leva_so_o_arquivo_final(self):
        self.env.company.sign_oca_send_sign_request_copy = True
        pedido = self._pedido([(self.autor, self.role)])
        self._assinar(pedido.signer_ids)
        msgs = self.env['mail.message'].search([
            ('partner_ids', 'in', self.autor.ids),
            ('subject', 'in', ['Signed document', 'Documento assinado'])])
        self.assertEqual(len(msgs), 1, 'o e-mail final não saiu')
        self.assertEqual(msgs.attachment_ids, pedido.liber_final_document_id)

    def test_botao_recusa_pedido_nao_assinado(self):
        pedido = self._pedido([(self.autor, self.role)])
        with self.assertRaises(UserError):
            pedido.action_liber_final_document()
        self.assertFalse(pedido.liber_final_document_id)

    def test_botao_gera_para_pedido_assinado_antes_do_modulo(self):
        pedido = self._pedido([(self.autor, self.role)], record=self.contrato)
        self._assinar(pedido.signer_ids)
        # Simula um pedido antigo: sem arquivo final.
        pedido.liber_final_document_id.unlink()
        self.assertFalse(pedido.liber_final_document_id)
        pedido.action_liber_final_document()
        self.assertTrue(pedido.liber_final_document_id)
