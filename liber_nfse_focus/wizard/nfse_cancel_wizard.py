# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class NfseFocusCancelWizard(models.TransientModel):
    _name = 'nfse.focus.cancel.wizard'
    _description = 'Cancelar NFS-e (Focus)'

    move_id = fields.Many2one('account.move', required=True, readonly=True)
    justificativa = fields.Text(
        required=True,
        help="De 15 a 255 caracteres. Vai para a prefeitura.")

    def action_confirmar(self):
        self.ensure_one()
        texto = (self.justificativa or '').strip()
        if not 15 <= len(texto) <= 255:
            raise UserError(_(
                "A justificativa precisa ter de 15 a 255 caracteres (tem %s).",
                len(texto)))
        self.move_id._nfse_cancelar(texto)
        return {'type': 'ir.actions.act_window_close'}
