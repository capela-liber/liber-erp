# -*- coding: utf-8 -*-
"""A regra do acompanhamento, sem banco: é lógica pura."""
from datetime import date

from odoo.tests import BaseCase, tagged

from ..models import monitor_rules as R

SEXTA = date(2026, 12, 4)
SEGUNDA = date(2026, 12, 7)
HOJE = date(2026, 12, 12)          # sábado


@tagged('post_install', '-at_install')
class TestMonitorRules(BaseCase):

    def test_dias_uteis_pula_o_fim_de_semana(self):
        self.assertEqual(R.dias_uteis(SEXTA, SEGUNDA), 1)
        self.assertEqual(R.dias_uteis(SEXTA, date(2026, 12, 6)), 0,
                         "sábado e domingo não contam contra quem embala")
        self.assertEqual(R.dias_uteis(SEGUNDA, SEGUNDA), 0)
        self.assertEqual(R.dias_uteis(SEGUNDA, SEXTA), 0,
                         "data no futuro não dá dia negativo")
        self.assertEqual(R.dias_uteis(False, HOJE), 0)

    def test_pago_sem_nota_atrasa_depois_do_prazo(self):
        r = R.classifica('Aprovado', False, False, HOJE,
                         data_pedido=date(2026, 12, 11), prazo_nota=1)
        self.assertEqual(r['etapa'], R.PAGO_SEM_NOTA)
        self.assertFalse(r['atrasado'], "1 dia com prazo de 1 ainda cabe")
        r = R.classifica('Aprovado', False, False, HOJE,
                         data_pedido=date(2026, 12, 1), prazo_nota=1)
        self.assertTrue(r['atrasado'])
        self.assertEqual(r['dias'], 11)

    def test_em_aberto_espera_pagamento_e_nunca_atrasa(self):
        r = R.classifica('Em aberto', False, False, HOJE,
                         data_pedido=date(2026, 9, 1))
        self.assertEqual(r['etapa'], R.AGUARDANDO_PAGAMENTO)
        self.assertFalse(r['atrasado'])

    def test_aprovado_com_entrega_validada_saiu(self):
        """O achado da auditoria: o Olist diz "Aprovado" para pedido que já
        saiu. Quem manda é a entrega validada na casa."""
        r = R.classifica('Aprovado', True, 'validada', HOJE,
                         data_pedido=date(2026, 11, 8),
                         data_faturamento=date(2026, 11, 9),
                         data_validacao=date(2026, 12, 10), prazo_entrega=10)
        self.assertEqual(r['etapa'], R.SAIU)
        self.assertEqual(r['desde'], date(2026, 12, 10))
        self.assertFalse(r['atrasado'])
        r = R.classifica('Aprovado', True, 'validada', HOJE,
                         data_validacao=date(2026, 11, 20), prazo_entrega=10)
        self.assertTrue(r['atrasado'])

    def test_enviado_com_nota_e_entrega_aberta_nao_saiu(self):
        """"Enviado" é a etiqueta nascida, não o pacote saído."""
        r = R.classifica('Enviado', True, 'aberta', HOJE,
                         data_faturamento=date(2026, 12, 9), prazo_pacote=1)
        self.assertEqual(r['etapa'], R.NOTA_SEM_PACOTE)
        self.assertEqual(r['dias'], 2, "quinta e sexta")
        self.assertTrue(r['atrasado'])

    def test_nota_sem_entrega_nenhuma_tambem_e_pacote_por_validar(self):
        r = R.classifica('Faturado', True, False, HOJE,
                         data_faturamento=date(2026, 12, 11))
        self.assertEqual(r['etapa'], R.NOTA_SEM_PACOTE)
        self.assertFalse(r['atrasado'])

    def test_entregue_cancelado_e_nao_entregue(self):
        self.assertEqual(
            R.classifica('Entregue', True, 'validada', HOJE)['etapa'],
            R.ENTREGUE)
        self.assertEqual(
            R.classifica('Aprovado', True, 'validada', HOJE,
                         data_entrega=date(2026, 12, 1))['etapa'],
            R.ENTREGUE, "a data de entrega vale mesmo com situação velha")
        self.assertEqual(
            R.classifica('Cancelado', True, 'aberta', HOJE)['etapa'],
            R.CANCELADO)
        r = R.classifica('Não entregue', True, 'validada', HOJE,
                         data_pedido=date(2026, 12, 11))
        self.assertEqual(r['etapa'], R.NAO_ENTREGUE)
        self.assertTrue(r['atrasado'], "não entregue pede ação sempre")

    def test_entrega_cancelada_fica_fora(self):
        r = R.classifica('Enviado', True, 'cancelada', HOJE)
        self.assertEqual(r['etapa'], R.FORA)
        self.assertFalse(r['atrasado'])

    def test_resumo_de_entrega_desconhecido_estoura(self):
        with self.assertRaises(ValueError):
            R.classifica('Aprovado', True, 'done', HOJE)

    # ---- gravidade: a fila vista por quem comprou

    def test_pago_ha_uma_semana_sem_sair_e_critico(self):
        nivel, motivo = R.gravidade(R.PAGO_SEM_NOTA, True, 8, 8)
        self.assertEqual(nivel, R.CRITICO)
        self.assertIn("8 dias", motivo)
        nivel, _m = R.gravidade(R.NOTA_SEM_PACOTE, True, 5, 7)
        self.assertEqual(nivel, R.CRITICO,
                         "com nota ou sem nota, o cliente espera igual")

    def test_fora_do_prazo_recente_e_alerta(self):
        self.assertEqual(R.gravidade(R.PAGO_SEM_NOTA, True, 3, 3)[0], R.ALERTA)
        self.assertEqual(R.gravidade(R.PAGO_SEM_NOTA, False, 1, 1)[0],
                         R.NO_PRAZO)

    def test_especial_sobe_um_nivel(self):
        self.assertEqual(
            R.gravidade(R.PAGO_SEM_NOTA, False, 0, 0, especial=True)[0],
            R.ALERTA, "especial ainda na casa já pede atenção")
        self.assertEqual(
            R.gravidade(R.NOTA_SEM_PACOTE, True, 2, 3, especial=True)[0],
            R.CRITICO)

    def test_saiu_e_fechado_sem_confirmacao_por_mais_que_demore(self):
        """Decisão do dono (12/12/2026): saiu da casa é trabalho fechado. A
        confirmação que falta é do Olist, não da expedição."""
        for dias, espera, atrasado in ((4, 6, False), (12, 15, True),
                                       (90, 95, True)):
            nivel, motivo = R.gravidade(R.SAIU, atrasado, dias, espera)
            self.assertEqual(nivel, R.SEM_CONFIRMACAO)
            self.assertIn("%d dias" % dias, motivo)
        self.assertEqual(
            R.gravidade(R.SAIU, True, 30, 35, especial=True,
                        tem_rastreio=False)[0],
            R.SEM_CONFIRMACAO, "nem especial nem sem rastreio reabrem")
        self.assertNotIn(R.SAIU, R.EM_ANDAMENTO)

    def test_nao_entregue_e_sempre_critico_e_quem_nao_pagou_espera(self):
        self.assertEqual(R.gravidade(R.NAO_ENTREGUE, True, 1, 1)[0], R.CRITICO)
        self.assertEqual(
            R.gravidade(R.AGUARDANDO_PAGAMENTO, False, 40, 40)[0],
            R.AGUARDANDO_CLIENTE, "quem não pagou não está esperando a casa")
        self.assertEqual(R.gravidade(R.ENTREGUE, False, 0, 30),
                         (R.ENCERRADO, False))

    def test_bonificacao_nao_diz_que_pagou(self):
        _n, motivo = R.gravidade(R.NOTA_SEM_PACOTE, True, 3, 5,
                                 bonificacao=True)
        self.assertIn("Bonificação há 5 dias", motivo)
        self.assertNotIn("Pagou", motivo)


@tagged("post_install", "-at_install")
class TestSaiuParcial(BaseCase):
    """Despachado com falta: parte saiu, a backorder espera (14/12/2026)."""

    def test_parcial_tem_etapa_propria_e_conta_como_andamento(self):
        r = R.classifica('Aprovado', True, 'parcial', date(2026, 12, 14),
                         data_pedido=date(2026, 12, 8),
                         data_validacao=date(2026, 12, 10))
        self.assertEqual(r['etapa'], R.SAIU_PARCIAL)
        self.assertEqual(r['desde'], date(2026, 12, 10))
        self.assertEqual(r['dias'], 4)
        self.assertFalse(r['atrasado'])
        self.assertIn(R.SAIU_PARCIAL, R.EM_ANDAMENTO)

    def test_parcial_passa_do_prazo_de_entrega_vira_alerta(self):
        r = R.classifica('Aprovado', True, 'parcial', date(2026, 12, 30),
                         data_validacao=date(2026, 12, 10), prazo_entrega=10)
        self.assertTrue(r['atrasado'])
        nivel, motivo = R.gravidade(R.SAIU_PARCIAL, True, 15, 22)
        self.assertEqual(nivel, R.ALERTA)
        self.assertIn("falta enviar", motivo)
        self.assertEqual(R.gravidade(R.SAIU_PARCIAL, False, 3, 5)[0],
                         R.NO_PRAZO)

    def test_entregue_vence_parcial(self):
        r = R.classifica('Entregue', True, 'parcial', date(2026, 12, 14),
                         data_entrega=date(2026, 12, 13))
        self.assertEqual(r['etapa'], R.ENTREGUE)

    def test_despacho_parcial_zera_a_criticidade(self):
        """Pago há 8 dias sem sair é Crítico; saiu parte, o relógio recomeça."""
        antes = R.gravidade(R.NOTA_SEM_PACOTE, True, 6, 8)[0]
        self.assertEqual(antes, R.CRITICO)
        r = R.classifica('Aprovado', True, 'parcial', date(2026, 12, 14),
                         data_pedido=date(2026, 12, 6),
                         data_validacao=date(2026, 12, 14))
        nivel, _m = R.gravidade(r['etapa'], r['atrasado'], r['dias'], 8)
        self.assertEqual(r['dias'], 0)
        self.assertEqual(nivel, R.NO_PRAZO)

    def test_cor_do_cartao_e_a_gravidade(self):
        """O quadro pinta o cartão com a cor da etiqueta da lista."""
        self.assertEqual(R.cor(R.CRITICO), R.COR_VERMELHO)
        self.assertEqual(R.cor(R.ALERTA), R.COR_LARANJA)
        self.assertEqual(R.cor(R.NO_PRAZO), R.COR_VERDE)
        self.assertEqual(R.cor(R.AGUARDANDO_CLIENTE), R.COR_AZUL)
        self.assertEqual(R.cor(R.SEM_CONFIRMACAO), R.COR_SEM,
                         "o que já saiu da casa não disputa atenção")
        self.assertEqual(R.cor(R.ENCERRADO), R.COR_SEM)
        self.assertEqual(R.cor(False), R.COR_SEM, "sem gravidade, sem cor")
        self.assertEqual(R.cor('xyz'), R.COR_SEM)

    def test_backorder_tem_prazos_proprios(self):
        r = R.classifica('Aprovado', True, 'parcial', date(2026, 12, 20),
                         data_validacao=date(2026, 12, 14),
                         prazo_entrega=30, prazo_backorder=5)
        self.assertTrue(r['atrasado'], "o prazo da backorder, não o de entrega")
        self.assertEqual(R.gravidade(R.SAIU_PARCIAL, True, 6, 8)[0], R.ALERTA)

    def test_backorder_esquecida_vira_critico(self):
        self.assertEqual(
            R.gravidade(R.SAIU_PARCIAL, True, 20, 30, critico_backorder=20)[0],
            R.CRITICO)
        self.assertEqual(
            R.gravidade(R.SAIU_PARCIAL, True, 19, 30, critico_backorder=20)[0],
            R.ALERTA)

    def test_critico_da_backorder_zero_desliga(self):
        self.assertEqual(
            R.gravidade(R.SAIU_PARCIAL, True, 400, 400, critico_backorder=0)[0],
            R.ALERTA)
