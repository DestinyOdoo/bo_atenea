# -*- coding: utf-8 -*-

from odoo import fields, models


class BoWsGoogleLog(models.Model):
    _inherit = 'bo.ws.google.log'

    action_type = fields.Selection(
        selection_add=[
            ('backup', 'Backup de cuenta'),
            ('delete', 'Inactivar cuenta en Google'),
            ('deactivation_request', 'Solicitud de baja'),
        ],
        ondelete={
            'backup': 'cascade',
            'delete': 'cascade',
            'deactivation_request': 'cascade',
        },
    )
