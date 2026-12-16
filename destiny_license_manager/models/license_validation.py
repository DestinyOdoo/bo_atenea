# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class LicenseValidation(models.Model):
    _name = 'license.validation'
    _description = 'Registro de Validación de Licencia'
    _order = 'validation_date desc'

    name = fields.Char('Nombre', compute='_compute_name', store=True)
    client_id = fields.Many2one('license.client', string='Cliente', required=True, ondelete='cascade')
    token_id = fields.Many2one('license.token', string='Token Usado', ondelete='set null')
    
    # Información de la Validación
    validation_date = fields.Datetime('Fecha de Validación', default=fields.Datetime.now, required=True)
    
    status = fields.Selection([
        ('success', 'Exitosa'),
        ('failed', 'Fallida')
    ], string='Estado', required=True)
    
    # Detalles de la Solicitud
    database_uuid = fields.Char('UUID de BD Solicitado')
    domain = fields.Char('Dominio Solicitado')
    ip_address = fields.Char('Dirección IP')
    user_agent = fields.Char('User Agent')
    
    # Resultado
    result_message = fields.Text('Mensaje de Resultado')
    error_details = fields.Text('Detalles del Error')
    
    # Datos Adicionales
    request_data = fields.Text('Datos de la Solicitud')
    response_data = fields.Text('Datos de la Respuesta')
    
    # Métricas
    response_time = fields.Float('Tiempo de Respuesta (ms)')

    @api.depends('client_id', 'validation_date', 'status')
    def _compute_name(self):
        for record in self:
            if record.client_id and record.validation_date:
                status_text = 'OK' if record.status == 'success' else 'FAIL'
                record.name = f"{record.client_id.client_name} - {status_text} - {record.validation_date.strftime('%Y-%m-%d %H:%M')}"
            else:
                record.name = 'Nueva Validación'

    @api.model
    def log_validation(self, client_id, status, **kwargs):
        """Crea un registro de validación"""
        values = {
            'client_id': client_id,
            'status': status,
        }
        values.update(kwargs)
        
        return self.create(values)

    @api.model
    def get_client_statistics(self, client_id, days=30):
        """Obtiene estadísticas de validación para un cliente"""
        from datetime import timedelta
        
        date_from = fields.Datetime.now() - timedelta(days=days)
        
        validations = self.search([
            ('client_id', '=', client_id),
            ('validation_date', '>=', date_from)
        ])
        
        total = len(validations)
        success = len(validations.filtered(lambda v: v.status == 'success'))
        failed = len(validations.filtered(lambda v: v.status == 'failed'))
        
        return {
            'total': total,
            'success': success,
            'failed': failed,
            'success_rate': (success / total * 100) if total > 0 else 0
        }