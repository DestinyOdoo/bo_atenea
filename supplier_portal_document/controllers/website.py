# -*- coding: utf-8 -*-

import json
import logging

from markupsafe import Markup

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)


class SupplierRegistrationWebsite(http.Controller):

    def _get_colombia_country(self):
        return request.env['res.country'].sudo().search(
            [('code', '=', 'CO')], limit=1,
        )

    def _get_states_for_country(self, country_id):
        if not country_id:
            return request.env['res.country.state']
        return request.env['res.country.state'].sudo().search([
            ('country_id', '=', int(country_id)),
        ], order='name')

    def _get_cities_for_state(self, state_id):
        if not state_id:
            return request.env['res.city']
        return request.env['res.city'].sudo().search([
            ('state_id', '=', int(state_id)),
        ], order='name')

    def _serialize_address_data(self):
        states = request.env['res.country.state'].sudo().search([], order='name')
        cities = request.env['res.city'].sudo().search([], order='name')
        return Markup(json.dumps({
            'states': [
                {
                    'id': state.id,
                    'name': state.name,
                    'country_id': state.country_id.id,
                }
                for state in states
            ],
            'cities': [
                {
                    'id': city.id,
                    'name': city.name,
                    'state_id': city.state_id.id if city.state_id else False,
                    'country_id': city.country_id.id if city.country_id else False,
                }
                for city in cities
            ],
        }))

    def _get_registration_form_values(self, error_message=None, success_message=None, form_data=None):
        env = request.env
        colombia = self._get_colombia_country()
        form_data = form_data or {}
        country_id = form_data.get('country_id') or (
            colombia.id if colombia else False
        )
        state_id = form_data.get('state_id')
        PartnerBank = env['res.partner.bank']
        acc_types = []
        if 'type' in PartnerBank._fields:
            acc_types = PartnerBank._fields['type'].selection
        if not acc_types:
            acc_types = [('savings', _('Savings')), ('current', _('Current'))]

        return {
            'error_message': error_message,
            'success_message': success_message,
            'form_data': form_data,
            'countries': env['res.country'].sudo().search([], order='name'),
            'default_country_id': colombia.id if colombia else False,
            'states': self._get_states_for_country(country_id),
            'cities': self._get_cities_for_state(state_id),
            'address_data_json': self._serialize_address_data(),
            'identification_types': env['l10n_latam.identification.type'].sudo().search([
                '|',
                ('country_id', '=', False),
                ('country_id', '=', colombia.id if colombia else 0),
            ], order='name'),
            'regime_types': env['l10n_co_edi_jorels.type_regimes'].sudo().search(
                [], order='name',
            ),
            'liability_types': env['l10n_co_edi_jorels.type_liabilities'].sudo().search(
                [], order='name',
            ),
            'banks': env['res.bank'].sudo().search([], order='name'),
            'acc_types': acc_types,
            'payment_platforms': env['supplier.payment.platform'].sudo().search(
                [], order='name',
            ),
        }

    @http.route(
        ['/proveedores/registro'],
        type='http',
        auth='public',
        website=True,
        sitemap=True,
    )
    def supplier_registration_form(self, **kwargs):
        values = self._get_registration_form_values(
            error_message=kwargs.get('error'),
            success_message=kwargs.get('success'),
        )
        return request.render(
            'supplier_portal_document.website_supplier_registration',
            values,
        )

    @http.route(
        ['/proveedores/registro/submit'],
        type='http',
        auth='public',
        website=True,
        methods=['POST'],
        csrf=True,
    )
    def supplier_registration_submit(self, **post):
        form_data = dict(post)
        form_data['tax_resident_co'] = bool(post.get('tax_resident_co'))
        try:
            request.env['res.partner'].sudo().with_context(
                website_id=request.website.id,
            ).create_from_supplier_registration({
                **form_data,
                'website_id': request.website.id,
            })
            return request.redirect(
                '/proveedores/registro?success=%s'
                % _('Registration completed successfully. Check your email to access the portal.')
            )
        except UserError as exc:
            _logger.info('Supplier registration validation failed: %s', exc)
            values = self._get_registration_form_values(
                error_message=str(exc),
                form_data=form_data,
            )
            return request.render(
                'supplier_portal_document.website_supplier_registration',
                values,
            )
        except Exception as exc:
            _logger.exception('Supplier registration failed: %s', exc)
            values = self._get_registration_form_values(
                error_message=_(
                    'An error occurred while saving your registration. '
                    'Please try again or contact support.'
                ),
                form_data=form_data,
            )
            return request.render(
                'supplier_portal_document.website_supplier_registration',
                values,
            )
