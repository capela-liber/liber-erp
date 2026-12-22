# -*- coding: utf-8 -*-
"""As regras do SAC, sem banco: achar o número e contar dias úteis."""
from datetime import date

from odoo.tests import BaseCase, tagged

from ..models import sac_rules as R

QUINTA = date(2026, 12, 17)
SEXTA = date(2026, 12, 18)
SABADO = date(2026, 12, 19)
SEGUNDA = date(2026, 12, 21)


@tagged('post_install', '-at_install')
class TestSacRules(BaseCase):

    def test_numero_no_assunto(self):
        self.assertEqual(R.numeros_citados("Pedido 1234 não chegou", ""),
                         ['1234'])
        self.assertEqual(R.numeros_citados("Re: Seu pedido 98765 saiu", ""),
                         ['98765'])

    def test_data_e_valor_no_assunto_nao_sao_pedido(self):
        self.assertEqual(
            R.numeros_citados("Comprei em 12/12/2026 por R$ 120,00", ""), [],
            "pedaço de data e de valor não é número de pedido")
        self.assertEqual(R.numeros_citados("Comprei 2 livros", ""), [],
                         "número curto é quantidade")

    def test_corpo_so_vale_numero_anunciado(self):
        corpo = ("Moro no CEP 01234567, telefone 11999998888. "
                 "Meu pedido nº 4321 ainda não chegou.")
        self.assertEqual(R.numeros_citados("Atraso", corpo), ['4321'],
                         "CEP e telefone soltos no corpo não contam")
        self.assertEqual(R.numeros_citados("", "Encomenda #555"), ['555'])

    def test_assunto_vem_antes_do_corpo_sem_repetir(self):
        self.assertEqual(
            R.numeros_citados("Pedido 777", "o pedido 777 e o pedido 888"),
            ['777', '888'])
        self.assertEqual(R.numeros_citados(False, None), [])

    def test_escolhe_o_aberto_mais_recente(self):
        candidatos = [
            (1, False, date(2026, 12, 10)),   # entregue, mais novo
            (2, True, date(2026, 11, 1)),     # aberto, antigo
            (3, True, date(2026, 12, 1)),     # aberto, recente
        ]
        self.assertEqual(R.escolhe_pedido(candidatos), 3)

    def test_sem_aberto_vale_o_mais_recente(self):
        self.assertEqual(R.escolhe_pedido([(1, False, date(2026, 1, 1)),
                                           (2, False, None),
                                           (3, False, date(2026, 6, 1))]), 3)
        self.assertFalse(R.escolhe_pedido([]))

    def test_d_mais_n_pula_o_fim_de_semana(self):
        self.assertEqual(R.soma_dias_uteis(QUINTA, 1), SEXTA)
        self.assertEqual(R.soma_dias_uteis(QUINTA, 2), SEGUNDA,
                         "2 dias úteis de quinta é segunda: sábado não despacha")
        self.assertEqual(R.soma_dias_uteis(SEXTA, 1), SEGUNDA)
        self.assertEqual(R.soma_dias_uteis(SABADO, 0), SEGUNDA,
                         "zero dias no sábado é a segunda")
        self.assertEqual(R.soma_dias_uteis(QUINTA, -3), QUINTA,
                         "negativo não volta no tempo")
        self.assertFalse(R.soma_dias_uteis(False, 2))

    def test_prazo_por_extenso_sem_codigo(self):
        """O cliente lê o prazo em palavras, nunca "D+2"."""
        self.assertEqual(R.prazo_por_extenso(2), "de 2 dias úteis")
        self.assertEqual(R.prazo_por_extenso(1), "de 1 dia útil")
        self.assertEqual(R.prazo_por_extenso(0), "para hoje")
        self.assertEqual(R.prazo_por_extenso(-4), "para hoje",
                         "negativo não promete o passado")
        self.assertEqual(R.prazo_por_extenso(False), "para hoje")
