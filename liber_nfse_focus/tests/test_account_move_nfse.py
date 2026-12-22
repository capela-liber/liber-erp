# -*- coding: utf-8 -*-
"""Fatura de serviço -> NFS-e, contra o banco de teste, com a Focus falsa.

O que se mocka é só a rede (o cliente da Focus); o ORM é o de verdade.
"""
from unittest.mock import patch

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import UserError
from odoo.tests import tagged

from ..models.res_company import ResCompany

AUTORIZADA = {
    'status': 'autorizado', 'numero': '123', 'codigo_verificacao': 'ABCD1234',
    'data_emissao': '2026-11-13T10:00:00-03:00',
    'url': 'https://nfe.prefeitura.sp.gov.br/nfe.aspx?n=123',
    'url_danfse': 'https://bucket.s3.amazonaws.com/123.pdf',
    'caminho_xml_nota_fiscal': '/arquivos/123.xml',
}


class FakeNfseClient(object):
    def __init__(self, resposta_emissao=None, resposta_consulta=None,
                 resposta_cancelamento=None, erro=None):
        self.resposta_emissao = resposta_emissao or {
            'status': 'processando_autorizacao'}
        self.resposta_consulta = resposta_consulta or AUTORIZADA
        self.resposta_cancelamento = resposta_cancelamento or {'status': 'cancelado'}
        self.erro = erro
        self.emissoes, self.cancelamentos, self.baixados = [], [], []

    def emitir_nfse(self, ref, payload):
        if self.erro:
            raise self.erro
        self.emissoes.append((ref, payload))
        return self.resposta_emissao

    def consultar_nfse(self, ref):
        return self.resposta_consulta

    def cancelar_nfse(self, ref, justificativa):
        self.cancelamentos.append((ref, justificativa))
        return self.resposta_cancelamento

    def baixar_documento(self, caminho):
        self.baixados.append(caminho)
        return b'%PDF' if caminho.endswith('.pdf') else b'<CompNfse/>'


@tagged('post_install', '-at_install', 'focus_nfse')
class TestAccountMoveNfse(AccountTestInvoicingCommon):

    chart_template = 'generic_coa'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'vat': '24768188000180',
            'focus_ambiente': 'homologacao',
            'focus_token_homologacao': 'tok-teste',
            'focus_regime_tributario': '3',
            'nfse_inscricao_municipal': '54731615',
            'nfse_codigo_municipio': '3550308',
            'nfse_item_lista_servico': '3158',
            'nfse_aliquota': 5.0,
            'nfse_ibs_cbs_classificacao': '000001',
            'nfse_codigo_nbs': '114031000',
            'nfse_codigo_indicador_operacao': '100301',
        })
        sp = cls.env.ref('base.state_br_sp')
        brasil = cls.env.ref('base.br')
        cls.company.partner_id.write({
            'street': 'Rua Paula Ney', 'nfe_numero': '428',
            'nfe_bairro': 'Vila Mariana', 'city': 'São Paulo', 'zip': '04107-021',
            'state_id': sp.id, 'country_id': brasil.id,
        })
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Cliente de Serviço', 'is_company': True,
            'vat': '16.509.486/0001-28', 'email': 'fiscal@exemplo.com.br',
            'street': 'Rua Milton Ribeiro', 'nfe_numero': '61',
            'nfe_bairro': 'Vila Guilherme', 'city': 'São Paulo',
            'zip': '02055-060', 'state_id': sp.id, 'country_id': brasil.id,
        })
        cls.servico = cls.env['product.product'].create({
            'name': 'Serviços editoriais gerais', 'type': 'service',
            'list_price': 1000.0,
        })
        cls.livro = cls.env['product.product'].create({
            'name': 'Livro', 'type': 'consu', 'list_price': 50.0})

    def _fatura(self, produtos=None, post=True, **vals):
        move = self.env['account.move'].create(dict({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id,
            'invoice_date': '2026-11-13',
            'invoice_line_ids': [(0, 0, {
                'product_id': p.id, 'name': p.name, 'quantity': 1,
                'price_unit': p.list_price, 'tax_ids': [(5, 0, 0)]})
                for p in (produtos or [self.servico])],
        }, **vals))
        if post:
            move.action_post()
        return move

    def _com_focus(self, fake):
        return patch.object(ResCompany, '_nfse_client', lambda self_: fake)

    # -- caminho feliz -------------------------------------------------
    def test_emite_consulta_e_anexa_na_fatura(self):
        fatura = self._fatura()
        self.assertTrue(fatura.nfse_eh_servico)
        fake = FakeNfseClient()
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
            self.assertEqual(fatura.nfse_status, 'processando_autorizacao')
            self.assertEqual(fatura.nfse_ambiente, 'homologacao')
            ref, payload = fake.emissoes[0]
            self.assertEqual(ref, 'EDLAB-%s-NFSE-%s' % (self.company.id, fatura.id))
            self.assertEqual(payload['prestador']['inscricao_municipal'], '54731615')
            self.assertEqual(payload['servico']['item_lista_servico'], '3158')
            self.assertEqual(payload['servico']['valor_servicos'], 1000.0)
            self.assertEqual(payload['tomador']['cnpj'], '16509486000128')
            self.assertEqual(payload['tomador']['endereco']['codigo_municipio'],
                             '3550308')
            self.assertIn('Serviços editoriais gerais',
                          payload['servico']['discriminacao'])
            self.assertEqual(payload['servico']['codigo_nbs'], '114031000')
            self.assertEqual(
                payload['servico']['ibs_cbs_classificacao_tributaria'], '000001')
            self.assertEqual(payload['servico']['codigo_indicador_operacao'], '100301')
            self.assertEqual(payload['consumidor_final'], 0)

            fatura.action_nfse_consultar()
        self.assertEqual(fatura.nfse_status, 'autorizado')
        self.assertEqual(fatura.nfse_numero, '123')
        self.assertEqual(fatura.nfse_codigo_verificacao, 'ABCD1234')
        anexos = self.env['ir.attachment'].search([
            ('res_model', '=', 'account.move'), ('res_id', '=', fatura.id)])
        self.assertEqual(set(anexos.mapped('name')),
                         {'NFSe-123.pdf', 'NFSe-123.xml'})

    def test_reconsultar_nao_duplica_anexos(self):
        fatura = self._fatura()
        fake = FakeNfseClient()
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
            fatura.action_nfse_consultar()
            fatura.action_nfse_consultar()
        self.assertEqual(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'account.move'), ('res_id', '=', fatura.id),
            ('name', 'like', 'NFSe-%')]), 2)
        self.assertEqual(len(fake.baixados), 2)

    def test_nfse_nao_toca_o_liber_nfe_xml(self):
        """NFS-e não tem chave de acesso: nada de nfe_key, nada de painel."""
        fatura = self._fatura()
        paineis_antes = self.env['nfe.xml.panel'].search_count([])
        with self._com_focus(FakeNfseClient()):
            fatura.action_nfse_emitir()
            fatura.action_nfse_consultar()
        self.assertFalse(fatura.nfe_key)
        self.assertFalse(fatura.nfe_xml_panel_id)
        self.assertEqual(self.env['nfe.xml.panel'].search_count([]), paineis_antes)
        # O XML não casa com o filtro do cron do painel ('nfe.xml' no nome) e
        # mora numa fatura, que o cron também pula.
        xml = self.env['ir.attachment'].search([
            ('res_model', '=', 'account.move'), ('res_id', '=', fatura.id),
            ('name', '=like', '%.xml')])
        self.assertTrue(xml)
        self.assertNotIn('nfe.xml', xml.name.lower())
        self.assertFalse(xml.nfe_xml_processed)
        # e o status da NF-e da fatura fica onde estava
        self.assertIn(fatura.focus_status, (False, 'nao_enviado'))

    def test_retencoes_vao_para_a_nota_e_o_liquido(self):
        fatura = self._fatura(post=False)
        fatura.write({'nfse_valor_ir': 15.0, 'nfse_valor_csll': 10.0,
                      'nfse_iss_retido': True})
        fatura.action_post()
        self.assertAlmostEqual(fatura.nfse_valor_liquido, 1000 - 15 - 10 - 50)
        fake = FakeNfseClient()
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
        servico = fake.emissoes[0][1]['servico']
        self.assertEqual(servico['valor_ir'], 15.0)
        self.assertEqual(servico['valor_csll'], 10.0)
        self.assertIs(servico['iss_retido'], True)

    def test_codigo_do_produto_vence_o_da_empresa(self):
        self.servico.product_tmpl_id.with_company(self.company).write(
            {'nfse_item_lista_servico': '5762'})
        fake = FakeNfseClient()
        with self._com_focus(fake):
            self._fatura().action_nfse_emitir()
        self.assertEqual(fake.emissoes[0][1]['servico']['item_lista_servico'], '5762')

    # -- edge cases ----------------------------------------------------
    def test_rejeitada_reemite_com_ref_nova(self):
        fatura = self._fatura()
        rejeicao = {'status': 'erro_autorizacao', 'erros': [
            {'codigo': 'E1', 'mensagem': 'Código de serviço inválido'}]}
        fake = FakeNfseClient(resposta_consulta=rejeicao)
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
            fatura.action_nfse_consultar()
            self.assertEqual(fatura.nfse_status, 'erro_autorizacao')
            self.assertIn('Código de serviço inválido', fatura.nfse_mensagem)
            fatura.action_nfse_emitir()
        primeira, segunda = fake.emissoes[0][0], fake.emissoes[1][0]
        self.assertEqual(segunda, primeira + '-R2')

    def test_fatura_com_mercadoria_nao_emite_nfse(self):
        fatura = self._fatura(produtos=[self.servico, self.livro])
        self.assertFalse(fatura.nfse_eh_servico)
        with self._com_focus(FakeNfseClient()), self.assertRaises(UserError):
            fatura.action_nfse_emitir()

    # -- livro digital: serviço no estoque, livro na nota -----------------
    def _livro_digital(self, tipo='ebook'):
        """Ficha que o liber_metabooks_integration tornou `service`."""
        if 'metabooks_product_type' not in self.env['product.template']._fields:
            self.skipTest("liber_metabooks_integration não instalado: não há "
                          "tipo de livro para marcar o digital")
        # o tipo de livro é dado de referência do Metabooks: só o grupo dele cria
        BookType = self.env['metabooks.book.type'].sudo()
        book_type = (BookType.search([('name', '=', tipo)], limit=1)
                     or BookType.create({'name': tipo}))
        ficha = self.env['product.template'].create({
            'name': 'Livro digital (%s)' % tipo, 'type': 'consu',
            'list_price': 30.0, 'metabooks_product_type': book_type.id})
        # a premissa do defeito: o digital É serviço na ficha
        self.assertEqual(ficha.type, 'service')
        return ficha.product_variant_id

    def test_fatura_so_de_ebook_nao_e_fatura_de_servico(self):
        """A fatura mensal da Bookwire: toda `service`, e é NF-e (13/11/2026)."""
        fatura = self._fatura(produtos=[self._livro_digital('ebook'),
                                        self._livro_digital('abook')])
        self.assertFalse(fatura.nfse_eh_servico)
        fake = FakeNfseClient()
        with self._com_focus(fake), self.assertRaises(UserError):
            fatura.action_nfse_emitir()
        self.assertFalse(fake.emissoes)
        self.assertEqual(fatura.nfse_status, 'nao_enviado')

    def test_ebook_junto_de_servico_tambem_nao_emite_nfse(self):
        fatura = self._fatura(produtos=[self.servico, self._livro_digital()])
        self.assertFalse(fatura.nfse_eh_servico)

    def test_servico_de_verdade_continua_nfse(self):
        """Edge: o tipo impresso (pbook) numa ficha de serviço não desvia."""
        self.assertTrue(self.servico.product_tmpl_id._nfse_e_servico())
        self.assertFalse(self.livro.product_tmpl_id._nfse_e_servico())
        self.assertTrue(self._fatura().nfse_eh_servico)

    def test_cancelamento_traz_o_xml_dele(self):
        fatura = self._fatura()
        fake = FakeNfseClient()
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
            fatura.action_nfse_consultar()
            fake.resposta_consulta = dict(
                AUTORIZADA, status='cancelado',
                caminho_xml_cancelamento='/arquivos/123-canc.xml')
            wizard = self.env['nfse.focus.cancel.wizard'].create({
                'move_id': fatura.id,
                'justificativa': 'Serviço faturado em duplicidade'})
            wizard.action_confirmar()
        self.assertEqual(fatura.nfse_status, 'cancelado')
        self.assertTrue(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'account.move'), ('res_id', '=', fatura.id),
            ('name', '=', 'NFSe-123-cancelamento.xml')]))

    # -- erros ---------------------------------------------------------
    def test_sem_inscricao_municipal_avisa_antes_de_enviar(self):
        self.company.nfse_inscricao_municipal = False
        fake = FakeNfseClient()
        with self._com_focus(fake), self.assertRaises(UserError) as ctx:
            self._fatura().action_nfse_emitir()
        self.assertIn('Inscrição municipal', str(ctx.exception))
        self.assertEqual(fake.emissoes, [])

    def test_nao_emite_duas_vezes(self):
        fatura = self._fatura()
        with self._com_focus(FakeNfseClient()):
            fatura.action_nfse_emitir()
            with self.assertRaises(UserError):
                fatura.action_nfse_emitir()

    def test_rascunho_nao_emite(self):
        with self._com_focus(FakeNfseClient()), self.assertRaises(UserError):
            self._fatura(post=False).action_nfse_emitir()

    def test_codigos_misturados_pedem_duas_notas(self):
        outro = self.env['product.product'].create({
            'name': 'Curso', 'type': 'service', 'list_price': 10.0})
        outro.product_tmpl_id.with_company(self.company).write(
            {'nfse_item_lista_servico': '5762'})
        with self._com_focus(FakeNfseClient()), self.assertRaises(UserError) as ctx:
            self._fatura(produtos=[self.servico, outro]).action_nfse_emitir()
        self.assertIn('códigos de serviço diferentes', str(ctx.exception))

    def test_nbs_misturado_pede_duas_notas(self):
        outro = self.env['product.product'].create({
            'name': 'Curso', 'type': 'service', 'list_price': 10.0})
        outro.product_tmpl_id.with_company(self.company).write(
            {'nfse_codigo_nbs': '122019000'})
        with self._com_focus(FakeNfseClient()), self.assertRaises(UserError) as ctx:
            self._fatura(produtos=[self.servico, outro]).action_nfse_emitir()
        self.assertIn('códigos NBS diferentes', str(ctx.exception))

    def test_sem_nbs_avisa_antes_de_enviar(self):
        self.company.nfse_codigo_nbs = False
        fake = FakeNfseClient()
        with self._com_focus(fake), self.assertRaises(UserError) as ctx:
            self._fatura().action_nfse_emitir()
        self.assertIn('Código NBS', str(ctx.exception))
        self.assertEqual(fake.emissoes, [])

    def test_cancelamento_recusado_pela_prefeitura(self):
        fatura = self._fatura()
        fake = FakeNfseClient(resposta_cancelamento={
            'status': 'erro_cancelamento',
            'erros': [{'codigo': 'C1', 'mensagem': 'Prazo expirado'}]})
        with self._com_focus(fake):
            fatura.action_nfse_emitir()
            fatura.action_nfse_consultar()
            with self.assertRaises(UserError) as ctx:
                fatura._nfse_cancelar('Serviço faturado em duplicidade')
        self.assertIn('Prazo expirado', str(ctx.exception))
        self.assertEqual(fatura.nfse_status, 'autorizado')
