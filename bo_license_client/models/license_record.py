# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models


class LicenseRecord(models.TransientModel):
    _name = 'license.record'
    _description = 'Licencias almacenadas'

    token = fields.Char('Token', readonly=True)
    expiration = fields.Char('Expiración', readonly=True)
    last_validated = fields.Char('Última validación', readonly=True)
    license_type = fields.Char('Tipo de licencia', readonly=True)
    client_name = fields.Char('Cliente', readonly=True)
    licensed_modules = fields.Text('Módulos licenciados (servidor)', readonly=True)
    modules = fields.Text('Módulos (legacy)', readonly=True)

    @api.model
    def _parse_stored_licenses(self):
        """Lee ir.config_parameter y retorna lista de licencias."""
        params = self.env['ir.config_parameter'].sudo()
        data_raw = params.get_param('backoffice.license.data', default='{}')
        token = params.get_param('backoffice.license.token')
        expiration = params.get_param('backoffice.license.expiration')
        last_validated = params.get_param('backoffice.license.last_validated')

        try:
            data = json.loads(data_raw or '{}')
        except Exception:
            data = {}

        licenses = data.get('licenses') if isinstance(data, dict) else []
        if isinstance(licenses, list) and licenses:
            return [item for item in licenses if isinstance(item, dict)]

        # Compatibilidad con formato legacy (una licencia)
        if token and expiration:
            return [{
                'token': token,
                'expiration': expiration,
                'last_validated': last_validated,
                'license_type': data.get('license_type') if isinstance(data, dict) else None,
                'client_name': data.get('client_name') if isinstance(data, dict) else None,
                'licensed_modules': data.get('licensed_modules') if isinstance(data, dict) else None,
                'modules': data.get('modules') if isinstance(data, dict) else None,
            }]
        return []

    @api.model
    def action_open_records(self):
        """Construye el dataset y abre la vista de licencias."""
        self.search([]).unlink()
        for item in self._parse_stored_licenses():
            modules = item.get('modules')
            if isinstance(modules, list):
                modules = ', '.join(str(module) for module in modules)
            lic_mod = item.get('licensed_modules')
            if isinstance(lic_mod, list):
                lic_mod = ', '.join(str(x) for x in lic_mod)
            self.create({
                'token': item.get('token'),
                'expiration': item.get('expiration'),
                'last_validated': item.get('last_validated'),
                'license_type': item.get('license_type'),
                'client_name': item.get('client_name'),
                'licensed_modules': lic_mod or '',
                'modules': modules or '',
            })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Licencias',
            'res_model': 'license.record',
            'view_mode': 'tree,form',
            'views': [(False, 'tree'), (False, 'form')],
            'target': 'new',
        }
