# -*- coding: utf-8 -*-
"""A venda do balcão vira cupom, e a falha do cupom não derruba a venda."""
from datetime import timedelta
from decimal import Decimal

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AUTORIZADA, REJEITADA, BalcaoNfceCase, FocusError, FocusFalsa


@tagged('post_install', '-at_install', 'liber_pos_nfce')
class TestPosOrderNfce(BalcaoNfceCase):

    # --- caminho feliz ------------------------------------------------
    def test_venda_paga_sai_com_nfce_autorizada(self):
        focus = FocusFalsa()
        pedido = self._pedido([(self.livro, 2, 50.0, 100.0)],
                              [(self.cartao, 100.0)])
        self._pagar(pedido, focus)

        self.assertEqual(pedido.state, 'paid')
        self.assertEqual(pedido.nfce_status, 'autorizado')
        self.assertEqual(pedido.nfce_chave,
                         '35261103004307000159650010000000011000000019')
        self.assertEqual(pedido.nfce_numero, '1')
        self.assertEqual(pedido.nfce_ambiente, 'homologacao')
        self.assertTrue(pedido.nfce_qrcode_url)
        self.assertTrue(pedido.nfce_emitida_em)
        self.assertTrue(pedido.nfce_pode_cancelar)

        ref, payload = focus.emissoes[0]
        self.assertEqual(ref, 'TESTE-NFCE-%s-%s' % (self.company.id, pedido.id))
        self.assertEqual(payload['cnpj_emitente'], '03004307000159')
        self.assertEqual(payload['items'][0]['codigo_produto'], '9780000000002')
        self.assertEqual(payload['items'][0]['cfop'], '5102')
        self.assertEqual(payload['formas_pagamento'], [
            {'forma_pagamento': '04', 'valor_pagamento': '100.00',
             'tipo_integracao': '2'}])

        xml = self.env['ir.attachment'].search([
            ('res_model', '=', 'pos.order'), ('res_id', '=', pedido.id)])
        self.assertEqual(len(xml), 1)
        self.assertTrue(xml.name.endswith('.xml'))

    def test_troco_sai_do_dinheiro(self):
        focus = FocusFalsa()
        pedido = self._pedido([(self.livro, 1, 50.0, 50.0)],
                              [(self.dinheiro, 100.0)], troco=50.0)
        self._pagar(pedido, focus)
        self.assertEqual(focus.emissoes[0][1]['formas_pagamento'], [
            {'forma_pagamento': '01', 'valor_pagamento': '50.00'}])

    def test_desconto_global_vira_desconto_dos_itens(self):
        """A linha negativa do pos_discount não pode ir como item."""
        focus = FocusFalsa()
        pedido = self._pedido(
            [(self.livro, 1, 50.0, 50.0), (self.marcador, 1, 10.0, 10.0),
             (self.marcador, 1, -6.0, -6.0)],
            [(self.dinheiro, 54.0)])
        self._pagar(pedido, focus)
        payload = focus.emissoes[0][1]
        self.assertEqual(len(payload['items']), 2)
        desconto = sum(Decimal(i.get('valor_desconto', '0'))
                       for i in payload['items'])
        self.assertEqual(desconto, Decimal('6.00'))
        self.assertEqual(pedido.nfce_status, 'autorizado')

    def test_operacao_do_caixa_decide_o_cfop(self):
        feira = self.env['nfe.operacao'].search(
            [('code', '=', '104'), ('sentido', '=', 'saida')], limit=1)
        self.assertTrue(feira, "A operação 104 vem com o liber_nfe_focus.")
        self.config.nfce_operacao_id = feira
        focus = FocusFalsa()
        self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                 [(self.dinheiro, 50.0)]), focus)
        self.assertEqual(focus.emissoes[0][1]['items'][0]['cfop'], '5104')

    def test_comprador_com_cpf_vai_no_cupom(self):
        cliente = self.env['res.partner'].create(
            {'name': 'Maria Leitora', 'vat': '123.456.789-09'})
        focus = FocusFalsa()
        self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                 [(self.dinheiro, 50.0)], partner=cliente), focus)
        payload = focus.emissoes[0][1]
        self.assertEqual(payload['cpf_destinatario'], '12345678909')

    def test_balcao_nao_escreve_os_campos_da_nfce(self):
        """O PDV devolve o pedido com todos os campos, os da NFC-e como false."""
        vindo = [{'uuid': 'x', 'amount_total': 1.0, 'nfce_status': False,
                  'nfce_chave': False, 'nfce_ref': False}]
        limpos = self.env['pos.order']._nfce_limpar_do_balcao(vindo)
        self.assertEqual(limpos, [{'uuid': 'x', 'amount_total': 1.0}])

    def test_status_vazio_conta_como_nao_emitida(self):
        focus = FocusFalsa()
        pedido = self._pedido([(self.livro, 1, 50.0, 50.0)],
                              [(self.dinheiro, 50.0)])
        pedido.write({'nfce_status': False})
        self._pagar(pedido, focus)
        self.assertEqual(pedido.nfce_status, 'autorizado')

    def test_forma_na_nfce_muda_com_o_caixa_aberto(self):
        """O caixa está aberto (setUpClass); o campo da NFC-e muda mesmo assim."""
        self.assertTrue(self.cartao.open_session_ids)
        self.cartao.nfce_forma_pagamento = '17'
        self.assertEqual(self.cartao.nfce_forma_pagamento, '17')

    def test_outros_campos_seguem_travados_com_o_caixa_aberto(self):
        with self.assertRaises(UserError):
            self.cartao.write({'name': 'Outro nome', 'nfce_forma_pagamento': '04'})

    # --- o que não sai com cupom ---------------------------------------
    def test_caixa_sem_nfce_nao_emite(self):
        self.config.nfce_enabled = False
        focus = FocusFalsa()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        self.assertEqual(focus.emissoes, [])
        self.assertEqual(pedido.nfce_status, 'nao_emitida')

    def test_pedido_para_fatura_nao_emite_cupom(self):
        """Vai sair NF-e 55 pela fatura; cupom também seria nota em dobro."""
        pedido = self._pedido([(self.livro, 1, 50.0, 50.0)],
                              [(self.dinheiro, 50.0)])
        pedido.to_invoice = True
        self.assertFalse(pedido._nfce_deve_emitir())

    # --- erros: a venda fica -------------------------------------------
    def test_falha_da_focus_nao_derruba_a_venda(self):
        focus = FocusFalsa(erro=FocusError("Falha de rede ao falar com a Focus"))
        pedido = self._pedido([(self.livro, 1, 50.0, 50.0)],
                              [(self.dinheiro, 50.0)])
        self._pagar(pedido, focus)
        self.assertEqual(pedido.state, 'paid')
        self.assertEqual(pedido.nfce_status, 'falha_envio')
        self.assertIn('rede', pedido.nfce_mensagem)
        # O agendamento reenvia com a MESMA referência.
        ref = pedido.nfce_ref
        focus.erro = None
        with self._com_focus(focus):
            self.env['pos.order']._cron_nfce_reenviar(commit=False)
        self.assertEqual(pedido.nfce_status, 'autorizado')
        self.assertEqual(focus.emissoes[-1][0], ref)

    def test_produto_sem_ncm_registra_o_motivo(self):
        self.company.focus_ncm_padrao = False
        focus = FocusFalsa()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        self.assertEqual(focus.emissoes, [])
        self.assertEqual(pedido.nfce_status, 'falha_envio')
        self.assertIn('NCM', pedido.nfce_mensagem)

    def test_rejeicao_avanca_a_referencia(self):
        focus = FocusFalsa(respostas=[REJEITADA, AUTORIZADA])
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        self.assertEqual(pedido.nfce_status, 'erro_autorizacao')
        self.assertIn('QR-Code', pedido.nfce_mensagem)
        primeira = pedido.nfce_ref
        with self._com_focus(focus):
            pedido.action_nfce_emitir()
        self.assertEqual(pedido.nfce_ref, primeira + '-R2')
        self.assertEqual(pedido.nfce_status, 'autorizado')

    def test_nao_emite_duas_vezes(self):
        focus = FocusFalsa()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        with self._com_focus(focus), self.assertRaises(UserError):
            pedido.action_nfce_emitir()

    # --- cancelamento --------------------------------------------------
    def test_cancela_dentro_dos_30_minutos(self):
        focus = FocusFalsa()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        assistente = self.env['liber.pos.nfce.cancel.wizard'].create({
            'order_id': pedido.id,
            'justificativa': 'Venda desfeita no balcão, cliente desistiu'})
        with self._com_focus(focus):
            assistente.action_cancelar()
        self.assertEqual(pedido.nfce_status, 'cancelado')
        self.assertEqual(len(focus.cancelamentos), 1)

    def test_nao_cancela_depois_dos_30_minutos(self):
        focus = FocusFalsa()
        pedido = self._pagar(self._pedido([(self.livro, 1, 50.0, 50.0)],
                                          [(self.dinheiro, 50.0)]), focus)
        pedido.nfce_emitida_em = fields.Datetime.now() - timedelta(minutes=31)
        self.assertFalse(pedido.nfce_pode_cancelar)
        with self.assertRaises(UserError):
            pedido.action_nfce_cancelar()
