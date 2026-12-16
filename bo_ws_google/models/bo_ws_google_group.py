# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoWsGoogleGroup(models.Model):
    _name = 'bo.ws.google.group'
    _description = 'Grupos de Google Workspace / Gmail'
    _order = 'name, email'

    name = fields.Char(string='Nombre del Grupo', required=True)
    email = fields.Char(
        string='Correo del Grupo',
        required=True,
        help='Ejemplo: ventas@dominio.com',
    )
    description = fields.Text(string='Descripción')
    google_group_id = fields.Char(string='ID Google Grupo', readonly=True, copy=False)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            'email_unique',
            'unique(email)',
            'El correo del grupo debe ser único.',
        ),
    ]

    @api.model
    def sync_from_google(self):
        from .bo_ws_google_api_client import BoWsGoogleApiClient
        return BoWsGoogleApiClient(self.env).sync_groups_catalog()
