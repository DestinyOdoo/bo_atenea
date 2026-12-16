# -*- coding: utf-8 -*-

from odoo import _, fields, models

from .bo_ws_google_api_client import BoWsGoogleApiClient


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ws_google_service_account_json = fields.Char(
        string='JSON Cuenta de Servicio',
        config_parameter='bo_ws_google.service_account_json',
        help='Contenido del archivo JSON de la cuenta de servicio de Google Cloud.',
    )
    ws_google_delegated_admin_email = fields.Char(
        string='Correo Administrador Delegado',
        config_parameter='bo_ws_google.delegated_admin_email',
        help='Cuenta de administrador de Workspace sobre la que actúa la delegación.',
    )
    ws_google_default_domain = fields.Char(
        string='Dominio Workspace',
        config_parameter='bo_ws_google.default_domain',
        help='Opcional. Ejemplo: empresa.com',
    )

    def action_ws_google_test_connection(self):
        self.ensure_one()
        client = BoWsGoogleApiClient(self.env)
        result = client.test_connection()
        total = result.get('usersTotal', 0)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Google Workspace'),
                'message': _('Conexión exitosa. Usuarios visibles: %s') % total,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_ws_google_sync_groups(self):
        self.ensure_one()
        result = self.env['bo.ws.google.group'].sync_from_google()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Grupos sincronizados'),
                'message': _(
                    'Total: %(total)s | Creados: %(created)s | Actualizados: %(updated)s'
                ) % result,
                'type': 'success',
                'sticky': False,
            },
        }
