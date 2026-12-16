# -*- coding: utf-8 -*-
from odoo import api, fields, models


class LicenseApiLog(models.Model):
    _name = 'license.api.log'
    _description = 'Log de llamadas API de licencias'
    _order = 'create_date desc'

    name = fields.Char('Referencia', compute='_compute_name', store=True)
    request_id = fields.Char('ID solicitud', index=True)
    endpoint = fields.Char('Endpoint', required=True, index=True)
    method = fields.Char('Método', default='POST')
    status = fields.Selection(
        [
            ('success', 'Éxito'),
            ('failed', 'Fallido'),
            ('error', 'Error'),
        ],
        string='Estado',
        required=True,
        index=True,
    )
    client_id = fields.Many2one('license.client', string='Cliente', ondelete='set null', index=True)
    token_id = fields.Many2one('license.token', string='Token', ondelete='set null')
    database_uuid = fields.Char('UUID BD')
    domain = fields.Char('Dominio')
    ip_address = fields.Char('IP')
    user_agent = fields.Char('User-Agent')
    message = fields.Text('Mensaje')
    error_details = fields.Text('Detalle error')
    response_time_ms = fields.Float('Tiempo respuesta (ms)')
    request_summary = fields.Text('Resumen solicitud (sanitizado)')

    @api.depends('endpoint', 'request_id', 'status')
    def _compute_name(self):
        for rec in self:
            rid = rec.request_id or '-'
            rec.name = f'{rec.endpoint or "?"} [{rec.status}] {rid}'
