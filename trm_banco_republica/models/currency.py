# -*- coding: utf-8 -*-
import requests
import logging
from datetime import datetime
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class ResCurrency(models.Model):
    _inherit = 'res.currency'

    def import_trm_from_api(self):
        url = "https://www.datos.gov.co/resource/32sa-8pi3.json?$order=vigenciadesde DESC&$limit=1"

        if self.name != 'USD':
            if self._context.get('show_message'):
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Moneda inválida',
                        'message': 'Esta función solo aplica para la moneda USD.',
                        'type': 'warning',
                        'sticky': False,
                    }
                }
            return

        try:
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()

            if data:
                valor = float(data[0]['valor'])  # Ejemplo: 4130.01
                fecha_str = data[0]['vigenciadesde']
                fecha = datetime.strptime(fecha_str[:10], '%Y-%m-%d').date()

                usd_currency = self.env.ref('base.USD')

                # Eliminar registro anterior si ya existe
                self.env['res.currency.rate'].sudo().search([
                    ('currency_id', '=', usd_currency.id),
                    ('name', '=', fecha),
                    ('company_id', '=', self.env.company.id),
                ]).unlink()

                rate_record = self.env['res.currency.rate'].sudo().create({
                    'currency_id': usd_currency.id,
                    'name': fecha,
                    'rate': 1.0,
                    'company_id': self.env.company.id,
                })

                rate_record.write({
                    'inverse_company_rate': valor
                })

                _logger.info(f"✅ TRM creada correctamente para {fecha}: {valor}")

                self.env['trm.api.log'].create({
                    'trm_date': fecha,
                    'trm_value': valor,
                    'status': 'success',
                    'message': 'Importación exitosa'
                })

                if self._context.get('show_message', False):
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'TRM Importada',
                            'message': f'TRM del {fecha} importada: ${valor}',
                            'type': 'success',
                            'sticky': False,
                            'next': {'type': 'ir.actions.client', 'tag': 'reload'},
                        }
                    }

            else:
                raise ValueError('Respuesta vacía del API')

        except Exception as e:
            _logger.error(f"❌ Error al importar TRM: {e}")
            self.env['trm.api.log'].create({
                'trm_date': fields.Date.today(),
                'status': 'error',
                'message': str(e)
            })

            if self._context.get('show_message', False):
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Error en TRM',
                        'message': str(e),
                        'type': 'danger',
                        'sticky': True,
                    }
                }

    @api.model
    def run_cron_import_trm(self):
        _logger.info(f"Ejecutando cron como: {self.env.user.name} (ID: {self.env.uid})")
        self.env.ref('base.USD').sudo().import_trm_from_api()
