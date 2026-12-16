# -*- coding: utf-8 -*-
from odoo import models, fields, api


class LicenseConfig(models.TransientModel):
    _name = 'license.config'
    _description = 'Configuración de Licencia'

    license_status = fields.Char('Estado de la Licencia', readonly=True)
    license_type = fields.Char('Tipo de Licencia', readonly=True)
    expiration_date = fields.Char('Fecha de Expiración', readonly=True)
    last_validation = fields.Char('Última Validación', readonly=True)
    client_name = fields.Char('Cliente', readonly=True)
    
    @api.model
    def get_license_info(self):
        """Obtiene información de la licencia actual"""
        from ..security import security
        
        try:
            is_valid, info = security.check_license_status(self.env)
            
            if is_valid:
                return {
                    'license_status': '✅ Licencia Válida',
                    'license_type': info.get('license_type', 'N/A'),
                    'expiration_date': info.get('expiration_date', 'N/A'),
                    'last_validation': info.get('last_validation', 'N/A'),
                    'client_name': info.get('client_name', 'N/A')
                }
            else:
                return {
                    'license_status': '❌ Licencia Inválida',
                    'license_type': 'N/A',
                    'expiration_date': 'N/A',
                    'last_validation': 'N/A',
                    'client_name': 'N/A'
                }
        except Exception as e:
            return {
                'license_status': f'⚠️ Error: {str(e)}',
                'license_type': 'N/A',
                'expiration_date': 'N/A',
                'last_validation': 'N/A',
                'client_name': 'N/A'
            }
    
    def action_validate_license(self):
        """Fuerza una validación de licencia"""
        from ..security import security
        
        try:
            success, message = security.validate_license(self.env)
            
            if success:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Éxito',
                        'message': message,
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Error',
                        'message': message,
                        'type': 'danger',
                        'sticky': True,
                    }
                }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': f'Error al validar licencia: {str(e)}',
                    'type': 'danger',
                    'sticky': True,
                }
            }