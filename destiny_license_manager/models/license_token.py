# -*- coding: utf-8 -*-
import jwt
import secrets
import logging
from datetime import datetime, timedelta
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

class LicenseToken(models.Model):
    _name = 'license.token'
    _description = 'Token de Licencia JWT'
    _order = 'create_date desc'

    name = fields.Char('Nombre', compute='_compute_name', store=True)
    client_id = fields.Many2one('license.client', string='Cliente', required=True, ondelete='cascade')
    
    # Token
    token = fields.Text('Token JWT', readonly=True, copy=False)
    token_hash = fields.Char('Hash del Token', readonly=True, index=True)
    
    # Fechas
    issue_date = fields.Datetime('Fecha de Emisión', default=fields.Datetime.now, required=True)
    expiration_date = fields.Datetime('Fecha de Expiración', required=True)
    
    # Estado
    is_active = fields.Boolean('Activo', compute='_compute_is_active', store=True)
    is_revoked = fields.Boolean('Revocado', default=False)
    revoke_date = fields.Datetime('Fecha de Revocación', readonly=True)
    revoke_reason = fields.Text('Motivo de Revocación')
    
    # Información de Validación
    validation_count = fields.Integer('Número de Validaciones', default=0, readonly=True)
    last_used = fields.Datetime('Último Uso', readonly=True)
    
    # Datos del Cliente en el momento de emisión
    database_uuid = fields.Char('UUID de BD', readonly=True)
    domain = fields.Char('Dominio', readonly=True)
    
    # Payload del Token
    payload_data = fields.Text('Datos del Payload', readonly=True)

    @api.depends('client_id', 'issue_date')
    def _compute_name(self):
        for record in self:
            if record.client_id and record.issue_date:
                record.name = f"Token {record.client_id.client_name} - {record.issue_date.strftime('%Y-%m-%d %H:%M')}"
            else:
                record.name = 'Nuevo Token'

    @api.depends('expiration_date', 'is_revoked')
    def _compute_is_active(self):
        now = fields.Datetime.now()
        for record in self:
            record.is_active = (
                not record.is_revoked and 
                record.expiration_date and 
                record.expiration_date > now
            )

    @api.model
    def _get_jwt_secret(self):
        """Obtiene o genera la clave secreta JWT"""
        ICP = self.env['ir.config_parameter'].sudo()
        secret = ICP.get_param('license.jwt_secret')
        
        if not secret:
            # Generar una clave secreta aleatoria de 64 caracteres
            secret = secrets.token_urlsafe(48)
            ICP.set_param('license.jwt_secret', secret)
        
        return secret

    @api.model
    def generate_token(self, client_id, domain=None, database_uuid=None, validity_days=15):
        """Genera un nuevo token JWT para un cliente"""
        client = self.env['license.client'].browse(client_id)
        
        if not client.exists():
            raise ValidationError(_('Cliente no encontrado'))
        
        # Verificar validez de la licencia
        is_valid, message = client.check_license_validity(domain)
        if not is_valid:
            raise ValidationError(_(f'Licencia no válida: {message}'))
        
        # Preparar datos
        now = datetime.utcnow()
        expiration = now + timedelta(days=validity_days)
        
        # Usar los datos proporcionados o los del cliente
        final_domain = domain or client.domain
        final_uuid = database_uuid or client.database_uuid
        
        # Payload del token
        payload = {
            'iss': 'backoffice-license-server',  # Issuer
            'sub': str(client.id),  # Subject (ID del cliente)
            'iat': int(now.timestamp()),  # Issued at
            'exp': int(expiration.timestamp()),  # Expiration
            'database_uuid': final_uuid,
            'domain': final_domain,
            'license_type': client.license_type,
            'api_key': client.api_key,
            'modules': client.licensed_modules or '',
            'client_name': client.client_name
        }
        
        # Generar token
        secret = self._get_jwt_secret()
        token = jwt.encode(payload, secret, algorithm='HS256')
        
        # Crear registro del token
        token_record = self.create({
            'client_id': client.id,
            'token': token,
            'token_hash': self._hash_token(token),
            'issue_date': now,
            'expiration_date': expiration,
            'database_uuid': final_uuid,
            'domain': final_domain,
            'payload_data': str(payload)
        })
        _logger.info(
            'Token generado | token_id=%s client_id=%s domain=%s uuid=%s expiration=%s',
            token_record.id, client.id, final_domain, final_uuid, expiration
        )
        
        # Actualizar última validación del cliente
        client.last_validation = now
        
        return token_record

    @api.model
    def validate_token(self, token_string):
        """Valida un token JWT"""
        try:
            secret = self._get_jwt_secret()
            
            # Decodificar token
            payload = jwt.decode(token_string, secret, algorithms=['HS256'])
            
            # Buscar registro del token
            token_hash = self._hash_token(token_string)
            token_record = self.search([('token_hash', '=', token_hash)], limit=1)
            
            if not token_record:
                _logger.warning('Token no encontrado en DB')
                return False, 'Token no encontrado en el sistema'
            
            # Verificar si está revocado
            if token_record.is_revoked:
                _logger.warning('Token revocado | token_id=%s', token_record.id)
                return False, 'Token revocado'
            
            # Actualizar contador de uso
            token_record.sudo().write({
                'validation_count': token_record.validation_count + 1,
                'last_used': fields.Datetime.now()
            })
            
            return True, payload
            
        except jwt.ExpiredSignatureError:
            _logger.warning('Token expirado al validar')
            return False, 'Token expirado'
        except jwt.InvalidTokenError as e:
            return False, f'Token inválido: {str(e)}'
        except Exception as e:
            return False, f'Error al validar token: {str(e)}'

    def _hash_token(self, token):
        """Genera un hash del token para indexación"""
        import hashlib
        return hashlib.sha256(token.encode()).hexdigest()[:32]

    def action_revoke(self):
        """Revoca el token"""
        for record in self:
            record.write({
                'is_revoked': True,
                'revoke_date': fields.Datetime.now()
            })
            _logger.info('Token revocado | token_id=%s client_id=%s', record.id, record.client_id.id)

    def action_revoke_with_reason(self):
        """Abre wizard para revocar con motivo"""
        # Aquí se podría implementar un wizard, por ahora solo revocamos
        self.action_revoke()

    @api.model
    def cron_cleanup_expired_tokens(self):
        """Cron para limpiar tokens expirados antiguos (más de 30 días)"""
        cutoff_date = datetime.now() - timedelta(days=30)
        old_tokens = self.search([
            ('expiration_date', '<', cutoff_date),
            ('is_active', '=', False)
        ])
        
        old_tokens.unlink()
        _logger.info('Cron limpieza tokens expirados | deleted=%s', len(old_tokens))
        
        return True