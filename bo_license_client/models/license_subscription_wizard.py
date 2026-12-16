# -*- coding: utf-8 -*-
from urllib.parse import urlencode, urlparse

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..security import security


class LicenseSubscriptionWizard(models.TransientModel):
    _name = 'license.subscription.wizard'
    _description = 'Wizard de actualización de suscripción'

    SUBSCRIPTION_CONNECT_URL = 'https://boffice.cloud/connect'

    license_package_key = fields.Selection(
        selection='_selection_license_package_key',
        string='Paquete de licencia',
        required=True,
    )
    active_employee_count = fields.Integer(
        string='Empleados activos',
        readonly=True,
        compute='_compute_payroll_plus_employee_data',
    )
    payroll_plus_range_key = fields.Selection(
        selection=[
            ('1_10', '1 a 10'),
            ('11_100', '11 a 100'),
            ('101_1000', '101 a 1000'),
            ('1001_I', '1001 en adelante'),
        ],
        string='Rango de empleados',
        readonly=True,
        compute='_compute_payroll_plus_employee_data',
    )

    @api.model
    def _selection_license_package_key(self):
        return [
            (key, key.replace('_', ' ').title())
            for key in self._get_available_license_package_keys()
        ]

    @api.model
    def _normalize_modules(self, modules_data):
        if not modules_data:
            return set()
        if isinstance(modules_data, str):
            return {
                item.strip()
                for item in modules_data.replace(';', ',').split(',')
                if item.strip()
            }
        if isinstance(modules_data, (list, tuple, set)):
            return {str(item).strip() for item in modules_data if str(item).strip()}
        return set()

    @api.model
    def _get_installed_module_names(self):
        modules = self.env['ir.module.module'].sudo().search([('state', '=', 'installed')])
        return set(modules.mapped('name'))

    @api.model
    def _get_available_license_package_keys(self):
        """
        Paquetes elegibles para wizard:
        - con al menos un módulo instalado
        - que no estén completamente cubiertos por licencias activas
        """
        installed = self._get_installed_module_names()
        covered_modules = self._get_covered_modules()
        available = []
        for key, package_modules in security.LICENSE_PACKAGE_MODULES.items():
            installed_in_package = installed & set(package_modules)
            if not installed_in_package:
                continue
            if installed_in_package.issubset(covered_modules):
                continue
            available.append(key)
        return available

    @api.model
    def _get_covered_modules(self):
        """
        Módulos actualmente cubiertos por licencias activas.
        Usa `covered_modules` y fallback a `modules`.
        """
        _is_valid, info = security.check_license_status(self.env)
        if not isinstance(info, dict):
            return set()
        covered = self._normalize_modules(info.get('covered_modules'))
        if covered:
            return covered
        return self._normalize_modules(info.get('modules'))

    @api.model
    def _get_default_license_package_key(self):
        available = self._get_available_license_package_keys()
        if available:
            return available[0]
        return False

    @api.model
    def _get_active_employee_count(self):
        try:
            employee_model = self.env['hr.employee'].sudo()
        except KeyError:
            return 0
        return employee_model.search_count([('active', '=', True)])

    @api.model
    def _get_payroll_plus_range_key(self, employee_count):
        if employee_count <= 10:
            return '1_10'
        if employee_count <= 100:
            return '11_100'
        if employee_count <= 1000:
            return '101_1000'
        return '1001_I'

    @api.depends('license_package_key')
    def _compute_payroll_plus_employee_data(self):
        for wizard in self:
            if wizard.license_package_key != 'payroll_plus':
                wizard.active_employee_count = 0
                wizard.payroll_plus_range_key = False
                continue
            employee_count = wizard._get_active_employee_count()
            wizard.active_employee_count = employee_count
            wizard.payroll_plus_range_key = wizard._get_payroll_plus_range_key(employee_count)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        values['license_package_key'] = self._get_default_license_package_key()
        return values

    def _get_subscription_connect_query_params(self, module_name):
        icp = self.env['ir.config_parameter'].sudo()
        db_uuid = icp.get_param('database.uuid') or ''
        base_url = (icp.get_param('web.base.url') or '').strip().rstrip('/')
        parsed = urlparse(base_url)
        if parsed.scheme and parsed.netloc:
            odoo_domain = parsed.hostname or parsed.netloc
        else:
            odoo_domain = ''
        callback_url = f'{base_url}/web' if base_url else ''
        bearer_token = security.ensure_bearer_token(self.env)
        token_ia_bo = security.ensure_token_ia_bo(self.env)
        return [
            ('db_uuid', db_uuid),
            ('db_name', odoo_domain),
            ('module', module_name or ''),
            ('odoo_domain', odoo_domain),
            ('callback_url', callback_url),
            ('bearer_token', token_ia_bo),
        ]

    def action_continue(self):
        self.ensure_one()
        module_name = self.license_package_key
        if not module_name:
            raise UserError('Debe seleccionar un paquete de licencia.')
        available = self._get_available_license_package_keys()
        if module_name not in available:
            raise UserError(
                'El paquete seleccionado no está instalado o ya cuenta con licencia activa.'
            )
        outbound_module_name = module_name
        if module_name == 'payroll_plus':
            range_key = self._get_payroll_plus_range_key(self._get_active_employee_count())
            outbound_module_name = f'payroll_plus_{range_key}'
        query = urlencode(self._get_subscription_connect_query_params(outbound_module_name))
        return {
            'type': 'ir.actions.act_url',
            'url': f'{self.SUBSCRIPTION_CONNECT_URL}?{query}',
            'target': 'new',
        }
