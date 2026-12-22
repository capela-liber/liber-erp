# -*- coding: utf-8 -*-
import ast
import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# O endereço do SAC que cada conta ganha por padrão: sac@<domínio da empresa>.
ALIAS_PADRAO = 'sac'


class OlistAccount(models.Model):
    # O alias é OPCIONAL (mixin leve): as contas já existem no prod, e uma
    # conta sem domínio de e-mail configurado continua funcionando sem SAC.
    _name = 'olist.account'
    _inherit = ['olist.account', 'mail.alias.mixin.optional']

    sac_responsavel_id = fields.Many2one(
        'res.users', string="Responsável do SAC",
        domain="[('share', '=', False)]",
        help="Passa a seguir o pedido quando o cliente escreve: recebe o "
             "aviso na caixa de entrada do Odoo. Vazio, ninguém é avisado — "
             "o envelope no quadro continua aparecendo.")
    sac_previsao_dias = fields.Integer(
        "Previsão padrão da próxima remessa (dias úteis)", default=2,
        help="Dias úteis que o assistente de resposta propõe para a segunda "
             "remessa de um pedido desmembrado (2 = dois dias úteis depois "
             "da resposta). Quem responde pode mudar caso a caso.")

    @api.constrains('sac_previsao_dias')
    def _check_sac_previsao_dias(self):
        for conta in self:
            if conta.sac_previsao_dias < 0:
                raise ValidationError(_(
                    "A previsão padrão do SAC não pode ser negativa."))

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values['alias_model_id'] = self.env['ir.model']._get_id('olist.order')
        # Quem escreve ao SAC é comprador que o Odoo ainda não conhece.
        values['alias_contact'] = 'everyone'
        # O domínio é o da EMPRESA DA CONTA, não o da empresa ativa: sem isto,
        # a conta de uma empresa criada por quem está em outra tentava um
        # segundo sac@ no domínio errado.
        if self.company_id.alias_domain_id:
            values['alias_domain_id'] = self.company_id.alias_domain_id.id
        if self.id:
            values['alias_defaults'] = defaults = ast.literal_eval(
                self.alias_defaults or '{}')
            defaults.update(account_id=self.id)
        return values

    def _sac_cria_alias_padrao(self):
        """Dá a cada conta sem endereço o `sac@` do domínio da empresa.

        Só quando o nome está livre naquele domínio: duas contas na mesma
        empresa, ou um `sac@` que já atende outra coisa, ficam sem — e o
        log diz qual, para alguém escolher o nome à mão na conta.
        """
        Alias = self.env['mail.alias'].sudo()
        for conta in self.filtered(lambda c: not c.alias_id):
            dominio = conta.company_id.alias_domain_id
            if not dominio:
                _logger.info("SAC: conta Olist %s sem domínio de e-mail na "
                             "empresa; endereço não criado.", conta.name)
                continue
            if Alias.search_count([('alias_name', '=', ALIAS_PADRAO),
                                   ('alias_domain_id', '=', dominio.id)]):
                _logger.warning("SAC: %s@%s já existe; a conta Olist %s fica "
                                "sem endereço até alguém escolher outro.",
                                ALIAS_PADRAO, dominio.name, conta.name)
                continue
            conta.alias_name = ALIAS_PADRAO
