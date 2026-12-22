# -*- coding: utf-8 -*-
"""A conferência: o ato que existe para o mês não sair pela metade."""

from psycopg2 import IntegrityError

from odoo import fields

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CloseCase


@tagged('post_install', '-at_install')
class TestChecks(CloseCase):

    def test_clean_month_has_no_blocking(self):
        """Caminho feliz: mês com uma nota postada e nada pendente."""
        self._invoice(nfe_key=self._key(1))
        close = self._close()
        close.action_run_checks()

        self.assertEqual(close.state, 'checked')
        self.assertTrue(close.check_ids, "a conferência tem de gravar linhas")
        drafts = close.check_ids.filtered(lambda c: c.code == 'drafts')
        self.assertEqual(drafts.level, 'ok')
        self.assertEqual(drafts.count, 0)

    def test_draft_blocks_the_month(self):
        """Rascunho é mês não fechado, e a conferência tem de dizer isso."""
        draft = self._invoice(post=False)
        close = self._close()
        close.action_run_checks()

        drafts = close.check_ids.filtered(lambda c: c.code == 'drafts')
        self.assertEqual(drafts.level, 'block')
        # Pelo display_name, e não pelo `name`: no 19 o rascunho não tem
        # número, e quem vai atrás dele na tela precisa de algo que o
        # identifique.
        self.assertIn(draft.display_name, drafts.item_ids.mapped('document'))
        self.assertGreaterEqual(close.blocking_count, 1)

    def test_posted_invoice_without_xml_is_a_warning(self):
        """Nota postada sem chave: documento que o contador não recebe."""
        without = self._invoice(nfe_key=False)
        close = self._close()
        close.action_run_checks()

        check = close.check_ids.filtered(lambda c: c.code == 'invoice_no_xml')
        self.assertEqual(check.level, 'warn')
        self.assertIn(without.name, check.item_ids.mapped('document'))

    def test_invoice_with_xml_stays_out_of_the_warning(self):
        """Borda: a nota COM chave não pode aparecer na lista das sem chave.

        Sem esta, um `nfe_key` em branco lido como string vazia e um lido como
        False dariam resultados diferentes, e a conferência acusaria nota que
        está em ordem.
        """
        with_key = self._invoice(nfe_key=self._key(7))
        close = self._close()
        close.action_run_checks()

        check = close.check_ids.filtered(lambda c: c.code == 'invoice_no_xml')
        self.assertNotIn(with_key.name, check.item_ids.mapped('document'))

    def test_checks_are_rebuilt_not_stacked(self):
        """Borda: conferir duas vezes não pode duplicar as linhas."""
        self._invoice(post=False)
        close = self._close()
        close.action_run_checks()
        first = len(close.check_ids)
        close.action_run_checks()

        self.assertEqual(len(close.check_ids), first,
                         "a segunda rodada substitui a primeira")

    def test_period_upside_down_is_refused(self):
        """Caso de erro: período de trás para frente não pode existir."""
        with self.assertRaises(UserError):
            self._close(date_from=self.date_to, date_to=self.date_from)

    def test_same_period_twice_is_refused(self):
        """Caso de erro: dois pacotes do mesmo mês competem pela verdade.

        Dentro de um savepoint porque o erro é do Postgres, e não do ORM: sem
        ele a transação fica envenenada e os testes seguintes morrem por
        arrasto, escondendo o que realmente falhou.
        """
        self._close()
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            with self.cr.savepoint():
                self._close()
                self.env.flush_all()

    def test_numbering_gap_ignores_other_months(self):
        """Borda: o prefixo do Odoo é ANUAL, e o mês é só a janela.

        Medindo os buracos só dentro do mês, toda nota emitida em qualquer
        outro mês do mesmo ano aparecia como faltando -- mil e seiscentos
        buracos falsos numa empresa só. A conferência tem de olhar o universo
        do prefixo, não o recorte.
        """
        june = fields.Date.to_date('2019-02-15')
        self._invoice(date=june)
        self._invoice(date=self.date_from)
        self._invoice(date=self.date_from)

        close = self._close()
        close.action_run_checks()

        gaps = close.check_ids.filtered(lambda c: c.code == 'gaps')
        self.assertEqual(
            gaps.count, 0,
            "nota de outro mês do mesmo prefixo não é buraco: %s"
            % gaps.item_ids.mapped('document'))

    def test_cancelled_number_is_not_a_gap(self):
        """Borda: a cancelada tem número, existe, e não é buraco."""
        self._invoice(date=self.date_from)
        cancelled = self._invoice(date=self.date_from)
        cancelled.button_cancel()
        self._invoice(date=self.date_from)

        close = self._close()
        close.action_run_checks()

        gaps = close.check_ids.filtered(lambda c: c.code == 'gaps')
        self.assertNotIn(cancelled.name, gaps.item_ids.mapped('document'))
