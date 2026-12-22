# -*- coding: utf-8 -*-
from odoo import models


class MailComposeMessage(models.TransientModel):
    _inherit = 'mail.compose.message'

    def _action_send_mail(self, auto_commit=False):
        """Modelo que promete prazo, enviado de um pedido do Olist: a promessa
        fica gravada no pedido (o assistente já grava; o compositor, não)."""
        for composer in self:
            if (composer.model == 'olist.order'
                    and composer.template_id.olist_sac_previsao
                    and composer.composition_mode == 'comment'):
                self.env['olist.order'].browse(
                    composer._evaluate_res_ids())._sac_grava_previsao_padrao()
        return super()._action_send_mail(auto_commit=auto_commit)
