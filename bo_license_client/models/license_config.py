# -*- coding: utf-8 -*-
from urllib.parse import urlencode, urlparse

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..security import security


def _sanitize_display_client_name(value):
    """Evita mostrar URLs erróneas en el campo Cliente."""
    if not value:
        return 'N/A'
    if not isinstance(value, str):
        return str(value)
    n = value.strip()
    low = n.lower()
    if low.startswith('http://') or low.startswith('https://'):
        return 'N/A'
    return n


# Etiquetas para los mismos keys que security.LICENSE_PACKAGE_MODULES
LICENSE_PACKAGE_LABELS = {
    'payroll_basic': 'Payroll Basic',
    'payroll_plus': 'Payroll Plus',
    'survey_partner': 'Survey Partner',
    'bo_ia_mp': 'BO IA Memory Point',
}


class LicenseConfig(models.TransientModel):
    _name = 'license.config'
    _description = 'Configuración de Licencia'

    SUBSCRIPTION_CONNECT_URL = (
        'https://boffice.cloud/connect'
    )

    license_status = fields.Char('Estado de la Licencia', readonly=True)
    license_type = fields.Char('Tipo de Licencia', readonly=True)
    expiration_date = fields.Char('Fecha de Expiración', readonly=True)
    last_validation = fields.Char('Última Validación', readonly=True)
    client_name = fields.Char('Cliente', readonly=True)
    licensed_applications = fields.Text('Paquetes con cobertura', readonly=True)
    unlicensed_applications = fields.Text('Paquetes con instalación sin cobertura', readonly=True)

    @api.model
    def _get_installed_module_names(self):
        """Nombres técnicos de módulos instalados."""
        modules = self.env['ir.module.module'].sudo().search([('state', '=', 'installed')])
        return set(modules.mapped('name'))

    @api.model
    def _get_available_license_package_keys(self):
        """Retorna paquetes instalados pendientes por licenciar."""
        return self.env['license.subscription.wizard']._get_available_license_package_keys()

    @api.model
    def _get_default_license_package_key(self):
        """Paquete por defecto para enviar en `module` al portal."""
        return self.env['license.subscription.wizard']._get_default_license_package_key() or ''

    @api.model
    def _normalize_modules_from_license(self, modules_data):
        """Normaliza módulos licenciados a set[str]."""
        if not modules_data:
            return set()
        if isinstance(modules_data, str):
            raw_items = modules_data.replace(';', ',').split(',')
            return {item.strip() for item in raw_items if item.strip()}
        if isinstance(modules_data, list):
            return {str(item).strip() for item in modules_data if str(item).strip()}
        return set()

    @api.model
    def _license_package_display_line(self, package_key):
        """Nombre legible y clave técnica entre paréntesis."""
        label = LICENSE_PACKAGE_LABELS.get(
            package_key,
            package_key.replace('_', ' ').title(),
        )
        return f'{label} ({package_key})'

    @api.model
    def _get_application_license_breakdown(self):
        """
        Paquetes de licencia (payroll_basic, payroll_plus, …) con módulos
        instalados en la base: cubiertos por la licencia vs pendientes.
        """
        is_valid, info = security.check_license_status(self.env)
        protected = security.PROTECTED_MODULES
        installed = self._get_installed_module_names()

        if is_valid:
            licensed = self._normalize_modules_from_license(info.get('modules'))
        else:
            licensed = set()
            if info:
                if info.get('covered_modules') is not None:
                    licensed = self._normalize_modules_from_license(
                        info.get('covered_modules')
                    )
                else:
                    licensed = self._normalize_modules_from_license(
                        info.get('modules')
                    )
        licensed &= protected

        covered_lines = []
        pending_lines = []
        for package_key, mods in security.LICENSE_PACKAGE_MODULES.items():
            mod_set = set(mods)
            installed_here = installed & mod_set
            if not installed_here:
                continue
            line = self._license_package_display_line(package_key)
            if installed_here <= licensed:
                covered_lines.append(line)
            else:
                pending_lines.append(line)
        return sorted(covered_lines), sorted(pending_lines)

    @api.model
    def default_get(self, fields_list):
        """Precarga el wizard con estado de licencia y cobertura por app."""
        values = super().default_get(fields_list)
        values.update(self.get_license_info())
        try:
            licensed_apps, unlicensed_apps = self._get_application_license_breakdown()
            values.update({
                'licensed_applications': '\n'.join(licensed_apps) if licensed_apps else 'N/A',
                'unlicensed_applications': '\n'.join(unlicensed_apps) if unlicensed_apps else 'N/A',
            })
        except Exception:
            values.update({
                'licensed_applications': 'N/A',
                'unlicensed_applications': 'N/A',
            })
        return values

    @api.model
    def cron_validate_license(self):
        """Método llamado por el cron para validar la licencia"""
        security.cron_validate_license(self.env)

    @api.model
    def _get_subscription_connect_query_params(self, module_name=None):
        """Parámetros enviados al portal /connect (GET), formato esperado por RBAC."""
        icp = self.env['ir.config_parameter'].sudo()
        db_uuid = icp.get_param('database.uuid') or ''
        base_url = (icp.get_param('web.base.url') or '').strip().rstrip('/')
        parsed = urlparse(base_url)
        if parsed.scheme and parsed.netloc:
            odoo_domain = parsed.hostname or parsed.netloc
        else:
            odoo_domain = ''
        selected_module_name = module_name or self._get_default_license_package_key()
        callback_url = f'{base_url}/web' if base_url else ''
        bearer_token = security.ensure_bearer_token(self.env)
        token_ia_bo = security.ensure_token_ia_bo(self.env)
        # Orden alineado con el portal: db_uuid, db_name, module, odoo_domain, callback_url, bearer_token, token_ia_bo
        return [
            ('db_uuid', db_uuid),
            ('db_name', odoo_domain),
            ('module', selected_module_name),
            ('odoo_domain', odoo_domain),
            ('callback_url', callback_url),
            ('bearer_token', token_ia_bo),
        ]

    @api.model
    def get_subscription_portal_url(self, module_name=None):
        """URL completa del portal /connect con query esperada por el portal RBAC."""
        query = urlencode(self._get_subscription_connect_query_params(module_name=module_name))
        return f'{self.SUBSCRIPTION_CONNECT_URL}?{query}'

    @api.model
    def get_subscription_banner_state(self):
        """Estado para el aviso global en el cliente web (backend)."""
        try:
            is_valid, info = security.check_license_status(self.env)
        except Exception:
            is_valid, info = False, {'error': 'No se pudo verificar la licencia.'}
        return {
            'show_warning': not is_valid,
            'portal_url': self.get_subscription_portal_url(
                module_name=self._get_default_license_package_key()
            ),
            'error_hint': (info or {}).get('error', '') if not is_valid else '',
        }

    @api.model
    def get_license_info(self):
        """Obtiene información de la licencia actual"""
        try:
            is_valid, info = security.check_license_status(self.env)
            
            if is_valid:
                return {
                    'license_status': '✅ Licencia Válida',
                    'license_type': info.get('license_type', 'N/A'),
                    'expiration_date': info.get('expiration_date', 'N/A'),
                    'last_validation': info.get('last_validation', 'N/A'),
                    'client_name': _sanitize_display_client_name(
                        info.get('client_name', 'N/A')
                    ),
                }
            else:
                err = (info or {}).get('error', '')
                status = '❌ Licencia Inválida'
                if err:
                    status = f'{status}: {err}'
                return {
                    'license_status': status,
                    'license_type': (info or {}).get('license_type', 'N/A'),
                    'expiration_date': (info or {}).get('expiration_date', 'N/A'),
                    'last_validation': (info or {}).get('last_validation', 'N/A'),
                    'client_name': _sanitize_display_client_name(
                        (info or {}).get('client_name', 'N/A')
                    ),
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
        try:
            success, message = security.validate_license(self.env)
            
            if success:
                licensed_apps, unlicensed_apps = self._get_application_license_breakdown()
                self.write({
                    'license_status': '✅ Licencia Válida',
                    'licensed_applications': '\n'.join(licensed_apps) if licensed_apps else 'N/A',
                    'unlicensed_applications': '\n'.join(unlicensed_apps) if unlicensed_apps else 'N/A',
                })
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

    def action_open_subscription_portal(self):
        """Abre wizard para seleccionar paquete y redirigir al portal."""
        return self.action_open_subscription_wizard()

    @api.model
    def action_open_subscription_wizard(self):
        """Abre wizard para selección de paquete de licencia."""
        available = self.env['license.subscription.wizard']._get_available_license_package_keys()
        if not available:
            raise UserError(
                'No hay paquetes instalados pendientes de licencia para actualizar.'
            )
        wizard = self.env['license.subscription.wizard'].create({
            'license_package_key': self._get_default_license_package_key(),
        })
        return {
            'name': 'Actualizar suscripción',
            'type': 'ir.actions.act_window',
            'res_model': 'license.subscription.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'res_id': wizard.id,
        }

    def action_open_subscription_portal_legacy(self):
        """Compatibilidad: abre directo al portal sin wizard."""
        self.ensure_one()
        module_name = self._get_default_license_package_key()
        if not module_name:
            raise UserError('No hay paquetes de licencia configurados.')
        available = self._get_available_license_package_keys()
        if available and module_name not in available:
            raise UserError(
                'El paquete seleccionado no tiene módulos instalados en esta base de datos.'
            )
        return {
            'type': 'ir.actions.act_url',
            'url': self.get_subscription_portal_url(module_name=module_name),
            'target': 'new',
        }

    def action_view_licenses(self):
        """Abre listado de licencias almacenadas en el cliente."""
        self.ensure_one()
        return self.env['license.record'].action_open_records()