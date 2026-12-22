# -*- coding: utf-8 -*-
"""O caixa da feira nasce emitindo NFC-e.

A afirmação: se a casa decidiu que feira emite cupom, nenhum caixa de feira
nasce sem ele -- e ninguém precisa lembrar de marcar. A Feira da USP de 2026
teve doze caixas, todos com a NFC-e desligada, porque a marca era por caixa
e o caixa de feira não se cria à mão.
"""
from odoo.tests import TransactionCase, tagged

from .common import FeiraComCupomMixin


@tagged('post_install', '-at_install', 'liber_fairs_pos_nfce')
class TestCaixaNasceComNfce(FeiraComCupomMixin, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._preparar_empresa()

    def test_o_caixa_nasce_com_o_cupom_e_a_operacao_de_feira(self):
        """Caminho feliz: Definições -> feira -> caixa."""
        self.env['res.config.settings'].create(
            {'fair_nfce_enabled': True}).execute()
        self.assertTrue(self.company.fair_nfce_enabled)
        fair = self._feira_na_praca()
        self.assertTrue(fair.nfce_enabled, "a feira herda o que a casa decidiu")
        caixa = self._abrir_caixa(fair)
        self.assertTrue(caixa.nfce_enabled)
        if self.op_feira:
            self.assertEqual(caixa.nfce_operacao_id, self.op_feira,
                             "fora do estabelecimento é a 104, não a da loja")

    def test_a_operacao_escolhida_vence_a_104(self):
        if not self.op_loja:
            self.skipTest("sem a operação 102 cadastrada")
        self.company.write({'fair_nfce_enabled': True,
                            'fair_nfce_operacao_id': self.op_loja.id})
        caixa = self._abrir_caixa(self._feira_na_praca())
        self.assertEqual(caixa.nfce_operacao_id, self.op_loja)

    def test_casa_que_nao_decidiu_continua_sem_cupom(self):
        """Edge: sem a definição nada muda para quem não emite."""
        self.company.fair_nfce_enabled = False
        fair = self._feira_na_praca()
        self.assertFalse(fair.nfce_enabled)
        self.assertFalse(self._abrir_caixa(fair).nfce_enabled)

    def test_feira_em_outro_estado_desliga_so_a_dela(self):
        """A ficha manda: a casa emite, esta feira não."""
        self.company.fair_nfce_enabled = True
        fair = self._feira_na_praca(nfce_enabled=False)
        self.assertFalse(self._abrir_caixa(fair).nfce_enabled)
        outra = self._feira_na_praca(nome='Feira de casa')
        self.assertTrue(self._abrir_caixa(outra, 'Outra operadora').nfce_enabled)

    def test_ligar_na_ficha_alcanca_caixa_aberto(self):
        """O caso da USP: a feira já está vendendo quando alguém percebe.

        O PDV recusa `write` em caixa com sessão aberta. A marca tem de
        chegar assim mesmo, sem mandar fechar caixa nenhum.
        """
        self.company.fair_nfce_enabled = False
        fair = self._feira_na_praca()
        caixa = self._abrir_caixa(fair)
        sessao = self.env['pos.session'].create({
            'config_id': caixa.id, 'user_id': self.env.user.id})
        sessao.action_pos_session_open()
        self.assertFalse(caixa.nfce_enabled)
        antes = sessao.state
        self.assertNotEqual(antes, 'closed')

        fair.nfce_enabled = True
        self.assertTrue(caixa.nfce_enabled)
        self.assertEqual(sessao.state, antes, "e o caixa segue como estava")
        if self.op_feira:
            self.assertEqual(caixa.nfce_operacao_id, self.op_feira)

        fair.nfce_enabled = False
        self.assertFalse(caixa.nfce_enabled)

    def test_caixa_fora_de_feira_nao_e_tocado(self):
        """Erro que não pode acontecer: ligar cupom no balcão da loja."""
        self.company.fair_nfce_enabled = True
        loja = self.env['pos.config'].create({'name': 'Balcão da loja'})
        self.assertFalse(loja.nfce_enabled)
