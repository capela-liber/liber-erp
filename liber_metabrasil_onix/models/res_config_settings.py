# -*- coding: utf-8 -*-
"""The SFTP to Meta Brasil, in Settings > Meta Brasil (Jorge, 16/12/2026).

The fields are the system parameters the send already reads
(liber_metabrasil_onix.sftp_*), so nothing else changes: switching the box
off is switching SFTP off. "Test SFTP" only connects and lists the folder.
"""
from odoo import _, fields, models
from odoo.exceptions import UserError

PARAM = 'liber_metabrasil_onix.sftp_'


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    metabrasil_sftp_enabled = fields.Boolean(
        'Send by SFTP', config_parameter=PARAM + 'enabled',
        help="Shows the Send by SFTP button on each generated send. Off, "
             "files are downloaded and uploaded by hand. A copy of "
             "production (dev, staging) should keep it off.")
    metabrasil_sftp_host = fields.Char(
        'SFTP Server', config_parameter=PARAM + 'host')
    metabrasil_sftp_port = fields.Integer(
        'SFTP Port', config_parameter=PARAM + 'port', default=22)
    metabrasil_sftp_user = fields.Char(
        'SFTP User', config_parameter=PARAM + 'user')
    metabrasil_sftp_password = fields.Char(
        'SFTP Password', config_parameter=PARAM + 'password')

    def action_metabrasil_sftp_test(self):
        """Connect with what is on the screen and list the folder."""
        self.ensure_one()
        config = {
            'host': self.metabrasil_sftp_host,
            'port': self.metabrasil_sftp_port or 22,
            'user': self.metabrasil_sftp_user,
            'password': self.metabrasil_sftp_password,
        }
        if not all(config.values()):
            raise UserError(_("Fill server, port, user and password first."))
        transport, client = self.env['metabrasil.send']._sftp_open(config)
        try:
            names = sorted(client.listdir('.'))
        except Exception as error:
            raise UserError(_("Connected, but could not list the folder: %s",
                              error))
        finally:
            client.close()
            transport.close()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success', 'title': _("SFTP to Meta Brasil"),
                'message': _("Connected to %(host)s. In the folder: %(names)s",
                             host=config['host'],
                             names=', '.join(names) or _("nothing")),
            },
        }
