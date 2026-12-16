# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoWsGoogleLog(models.Model):
    _name = 'bo.ws.google.log'
    _description = 'Registro de operaciones Google Workspace'
    _order = 'create_date desc, id desc'

    employee_id = fields.Many2one('hr.employee', string='Empleado', ondelete='set null')
    action_type = fields.Selection(
        [
            ('create', 'Crear usuario'),
            ('inactivate', 'Suspender usuario'),
            ('reactivate', 'Reactivar usuario'),
            ('password', 'Cambiar contraseña'),
            ('groups', 'Sincronizar grupos'),
            ('sync_groups', 'Sincronizar catálogo'),
            ('test_connection', 'Probar conexión'),
        ],
        string='Tipo de acción',
        required=True,
        ondelete={
            'create': 'cascade',
            'inactivate': 'cascade',
            'reactivate': 'cascade',
            'password': 'cascade',
            'groups': 'cascade',
            'sync_groups': 'cascade',
            'test_connection': 'cascade',
        },
    )
    detail = fields.Text(string='Detalle')
    http_status = fields.Integer(string='HTTP Status')
    error_message = fields.Text(string='Error')
    success = fields.Boolean(string='Éxito', compute='_compute_success', store=True)

    @api.depends('http_status', 'error_message')
    def _compute_success(self):
        for log in self:
            log.success = bool(
                log.http_status
                and 200 <= log.http_status < 300
                and not log.error_message
            )
