# -*- coding: utf-8 -*-
import secrets
import string
import logging
from datetime import timedelta
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)

class LicenseClient(models.Model):
    _name = 'license.client'
    _description = 'Cliente con Licencia'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'client_name'

    # Información del Cliente
    client_name = fields.Char('Nombre del Cliente', required=True)
    client_email = fields.Char('Email de Contacto', required=True)
    client_phone = fields.Char('Teléfono')
    company_name = fields.Char('Nombre de la Empresa')
    
    # Información de la Instalación
    database_uuid = fields.Char(
        'UUID de Base de Datos', 
        required=True, 
        index=True,
        help='Identificador único de la base de datos Odoo del cliente'
    )
    domain = fields.Char(
        'Dominio/IP', 
        required=True,
        help='Dominio o IP del servidor del cliente (ej: cliente.odoo.com)'
    )
    server_info = fields.Text('Información del Servidor', help='Datos adicionales del servidor')
    
    # Tipo y Estado de Licencia
    license_type = fields.Selection([
        ('subscription', 'Suscripción'),
        ('perpetual', 'Compra Única (Perpetua)')
    ], string='Tipo de Licencia', required=True, default='subscription')
    
    state = fields.Selection([
        ('draft', 'Borrador'),
        ('active', 'Activa'),
        ('suspended', 'Suspendida'),
        ('expired', 'Expirada'),
        ('cancelled', 'Cancelada')
    ], string='Estado', default='draft', required=True, tracking=True)
    
    # Fechas
    start_date = fields.Date('Fecha de Inicio', required=True, default=fields.Date.today)
    expiration_date = fields.Date(
        'Fecha de Expiración',
        help='Dejar vacío para licencias perpetuas'
    )
    last_validation = fields.Datetime('Última Validación', readonly=True)
    
    # Periodo de Suscripción
    subscription_period = fields.Selection([
        ('monthly', 'Mensual'),
        ('quarterly', 'Trimestral'),
        ('semiannual', 'Semestral'),
        ('annual', 'Anual')
    ], string='Periodo de Suscripción')
    
    auto_renew = fields.Boolean('Renovación Automática', default=True)
    
    # Módulos Licenciados
    licensed_modules = fields.Text(
        'Módulos Licenciados',
        help='Lista de módulos técnicos separados por coma (ej: module_a,module_b)'
    )
    
    # Seguridad
    api_key = fields.Char(
        'API Key del Cliente', 
        readonly=True, 
        copy=False,
        help='Clave única para identificar al cliente en las validaciones'
    )
    
    # Relaciones
    token_ids = fields.One2many('license.token', 'client_id', string='Tokens Generados')
    validation_ids = fields.One2many('license.validation', 'client_id', string='Validaciones')
    api_log_ids = fields.One2many('license.api.log', 'client_id', string='Logs API')
    
    # Contadores
    token_count = fields.Integer('Total de Tokens', compute='_compute_token_count')
    validation_count = fields.Integer('Total de Validaciones', compute='_compute_validation_count')
    api_log_count = fields.Integer('Logs API', compute='_compute_api_log_count')
    last_validation_status = fields.Selection([
        ('success', 'Exitosa'),
        ('failed', 'Fallida')
    ], string='Estado Última Validación', compute='_compute_last_validation_status')
    
    # Notas
    notes = fields.Text('Notas Internas')
    
    _sql_constraints = [
        ('api_key_unique', 'unique(api_key)', 'La API Key debe ser única!')
    ]

    @api.model
    def create(self, vals):
        # Generar API Key automáticamente
        if not vals.get('api_key'):
            vals['api_key'] = self._generate_api_key()
        
        # Si es perpetua, no tiene fecha de expiración
        if vals.get('license_type') == 'perpetual':
            vals['expiration_date'] = False
            vals['subscription_period'] = False
            vals['auto_renew'] = False
        
        record = super(LicenseClient, self).create(vals)
        _logger.info(
            'Licencia creada | client_id=%s uuid=%s domain=%s state=%s',
            record.id, record.database_uuid, record.domain, record.state
        )
        return record

    def write(self, vals):
        # Si cambia a perpetua, limpiar campos de suscripción
        if vals.get('license_type') == 'perpetual':
            vals['expiration_date'] = False
            vals['subscription_period'] = False
            vals['auto_renew'] = False
        
        result = super(LicenseClient, self).write(vals)
        for rec in self:
            _logger.info(
                'Licencia actualizada | client_id=%s state=%s expiration=%s',
                rec.id, rec.state, rec.expiration_date
            )
        return result

    def _generate_api_key(self):
        """Genera una API Key aleatoria de 32 caracteres"""
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(32))

    @api.depends('token_ids')
    def _compute_token_count(self):
        for record in self:
            record.token_count = len(record.token_ids)

    @api.depends('validation_ids')
    def _compute_validation_count(self):
        for record in self:
            record.validation_count = len(record.validation_ids)

    @api.depends('api_log_ids')
    def _compute_api_log_count(self):
        for record in self:
            record.api_log_count = len(record.api_log_ids)

    @api.depends('validation_ids')
    def _compute_last_validation_status(self):
        for record in self:
            last_validation = record.validation_ids.sorted('validation_date', reverse=True)[:1]
            record.last_validation_status = last_validation.status if last_validation else False

    @api.constrains('expiration_date', 'start_date')
    def _check_dates(self):
        for record in self:
            if record.expiration_date and record.expiration_date < record.start_date:
                raise ValidationError(_('La fecha de expiración no puede ser anterior a la fecha de inicio.'))

    def action_activate(self):
        """Activa la licencia"""
        for record in self:
            if record.license_type == 'subscription' and not record.expiration_date:
                raise UserError(_('Debe establecer una fecha de expiración para licencias de suscripción.'))
            record.state = 'active'
            _logger.info('Licencia activada | client_id=%s', record.id)

    def action_suspend(self):
        """Suspende la licencia"""
        self.write({'state': 'suspended'})
        _logger.info('Licencia suspendida | client_ids=%s', self.ids)

    def action_cancel(self):
        """Cancela la licencia"""
        self.write({'state': 'cancelled'})
        _logger.info('Licencia cancelada | client_ids=%s', self.ids)

    def action_reactivate(self):
        """Reactiva una licencia suspendida"""
        self.write({'state': 'active'})
        _logger.info('Licencia reactivada | client_ids=%s', self.ids)

    def action_renew(self):
        """Renueva la licencia (para suscripciones)"""
        for record in self:
            if record.license_type != 'subscription':
                raise UserError(_('Solo se pueden renovar licencias de suscripción.'))
            
            if not record.subscription_period:
                raise UserError(_('Debe establecer un periodo de suscripción.'))
            
            # Calcular nueva fecha de expiración
            current_expiration = record.expiration_date or fields.Date.today()
            
            period_days = {
                'monthly': 30,
                'quarterly': 90,
                'semiannual': 180,
                'annual': 365
            }
            
            days_to_add = period_days.get(record.subscription_period, 30)
            new_expiration = current_expiration + timedelta(days=days_to_add)
            
            record.write({
                'expiration_date': new_expiration,
                'state': 'active'
            })
            _logger.info(
                'Licencia renovada | client_id=%s new_expiration=%s period=%s',
                record.id, new_expiration, record.subscription_period
            )

    def check_license_validity(self, domain=None):
        """Verifica si la licencia es válida"""
        self.ensure_one()
        
        # Estado debe ser activo
        if self.state != 'active':
            _logger.warning('Licencia no activa | client_id=%s state=%s', self.id, self.state)
            return False, f'Licencia en estado: {self.state}'
        
        # Verificar dominio si se proporciona
        if domain and self.domain != domain:
            _logger.warning('Dominio no coincide | client_id=%s expected=%s got=%s', self.id, self.domain, domain)
            return False, f'Dominio no coincide. Esperado: {self.domain}, Recibido: {domain}'
        
        # Verificar expiración para suscripciones
        if self.license_type == 'subscription':
            if not self.expiration_date:
                _logger.warning('Suscripcion sin expiracion | client_id=%s', self.id)
                return False, 'Licencia de suscripción sin fecha de expiración'
            
            if self.expiration_date < fields.Date.today():
                # Actualizar estado a expirado
                self.state = 'expired'
                _logger.warning('Licencia expirada | client_id=%s expiration=%s', self.id, self.expiration_date)
                return False, f'Licencia expirada el {self.expiration_date}'
        
        return True, 'Licencia válida'

    def action_view_tokens(self):
        """Acción para ver los tokens generados"""
        self.ensure_one()
        return {
            'name': _('Tokens Generados'),
            'type': 'ir.actions.act_window',
            'res_model': 'license.token',
            'view_mode': 'tree,form',
            'domain': [('client_id', '=', self.id)],
            'context': {'default_client_id': self.id}
        }

    def action_view_validations(self):
        """Acción para ver las validaciones"""
        self.ensure_one()
        return {
            'name': _('Historial de Validaciones'),
            'type': 'ir.actions.act_window',
            'res_model': 'license.validation',
            'view_mode': 'tree,form',
            'domain': [('client_id', '=', self.id)],
            'context': {'default_client_id': self.id}
        }

    def action_view_api_logs(self):
        """Acción para ver los logs de llamadas API asociados al cliente."""
        self.ensure_one()
        return {
            'name': _('Logs API'),
            'type': 'ir.actions.act_window',
            'res_model': 'license.api.log',
            'view_mode': 'tree,form',
            'domain': [('client_id', '=', self.id)],
            'context': {'default_client_id': self.id},
        }

    @api.model
    def cron_check_expired_licenses(self):
        """Cron para marcar licencias expiradas"""
        today = fields.Date.today()
        expired_licenses = self.search([
            ('state', '=', 'active'),
            ('license_type', '=', 'subscription'),
            ('expiration_date', '<', today)
        ])
        
        expired_licenses.write({'state': 'expired'})
        _logger.info('Cron expiradas | updated=%s', len(expired_licenses))
        
        return True

    @api.model
    def cron_auto_renew_licenses(self):
        """Cron para renovar automáticamente licencias"""
        today = fields.Date.today()
        warning_date = today + timedelta(days=7)  # 7 días antes de expirar
        
        licenses_to_renew = self.search([
            ('state', '=', 'active'),
            ('license_type', '=', 'subscription'),
            ('auto_renew', '=', True),
            ('expiration_date', '<=', warning_date)
        ])
        
        for license in licenses_to_renew:
            try:
                license.action_renew()
            except Exception as e:
                # Log error pero continuar con las demás
                _logger.error('Error en renovacion automatica | client_id=%s error=%s', license.id, str(e))
                continue
        
        return True