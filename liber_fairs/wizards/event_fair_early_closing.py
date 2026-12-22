# -*- coding: utf-8 -*-
"""Fechar uma feira ANTES do último dia pede uma segunda resposta.

Em 28/11/2026, às 21:30 do penúltimo dia da Feira da USP, o Retorno foi
apertado na ficha errada de hora: a mesa inteira (1.817 exemplares) foi para
o trânsito, os seis caixas foram arquivados, a equipe perdeu o acesso e a
nota de retorno foi lançada. Desfez-se à mão na manhã seguinte, com a feira
para abrir.

O botão se chamava Retorno e ficava ao lado do Caixa, com a mesma cara dos
outros. Agora se chama Fechamento, é vermelho, e até o fim do último dia
abre esta janela: mostra quantos dias faltam e só fecha com o motivo escrito
-- que fica no histórico do evento, com o nome de quem fechou. Sem pergunta,
só a partir do dia seguinte ao encerramento.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EventFairEarlyClosing(models.TransientModel):
    _name = 'event.fair.early.closing'
    _description = 'Close a fair before its last day'

    fair_id = fields.Many2one(
        'event.fair', string='Fair', required=True, readonly=True,
        ondelete='cascade')
    date_end = fields.Date(related='fair_id.date_end', string='Last day')
    days_left = fields.Integer(
        string='Days left', compute='_compute_days_left',
        help="Counting today. On the last day of the fair it is 1.")
    reason = fields.Text(
        string='Why close now',
        help="Stays in the history of the event, with the name of who closed it.")

    @api.depends('fair_id')
    def _compute_days_left(self):
        for wizard in self:
            fair = wizard.fair_id
            wizard.days_left = (
                (fair.date_end - fair._fair_today()).days + 1
                if fair.date_end else 0)

    def action_confirm(self):
        self.ensure_one()
        motivo = (self.reason or '').strip()
        if len(motivo) < 10:
            raise UserError(_(
                "Say why the fair is being closed before it ends. One "
                "sentence is enough, but it has to be there."))
        fair = self.fair_id
        fair.message_post(body=_(
            "%(feira)s closed before the end of its last day (%(fim)s), by "
            "%(quem)s. Reason given: %(motivo)s",
            feira=fair.display_name,
            fim=fields.Date.to_string(fair.date_end),
            quem=self.env.user.display_name, motivo=motivo))
        return fair.with_context(fair_early_closing=True).action_return()
