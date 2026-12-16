# -*- coding: utf-8 -*-

import logging

from odoo import _, fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from werkzeug.exceptions import NotFound

_logger = logging.getLogger(__name__)


class BoHiringContractForm(http.Controller):

    def _applicant_from_token(self, token):
        token = (token or '').strip()
        if not token:
            raise NotFound()
        applicant = request.env['hr.applicant'].sudo().search([
            ('bo_hiring_contract_access_token', '=', token),
        ], limit=1)
        if not applicant:
            raise NotFound()
        return applicant

    def _parse_int(self, value):
        value = (value or '').strip()
        if not value:
            return False
        try:
            return int(value)
        except (TypeError, ValueError):
            return False

    def _parse_date(self, value):
        value = (value or '').strip()
        if not value:
            return False
        return fields.Date.to_date(value)

    def _state_records(self, country_id=None, selected_id=None, env=None):
        """States for a country; keep selected only if it belongs to that country."""
        env = env or request.env
        State = env['res.country.state'].sudo()
        states = State.browse()
        if country_id:
            states = State.search([('country_id', '=', country_id)], order='name')
        if selected_id:
            selected = State.browse(selected_id).exists()
            if selected and (
                not country_id or selected.country_id.id == country_id
            ):
                states |= selected
        return states.sorted(key=lambda state: (state.name or '').lower())

    def _city_records(self, state_id=None, country_id=None, selected_id=None, env=None):
        """Cities for a state/country, keeping a compatible selected value visible.

        Destiny city master data sometimes has country_id but an empty state_id.
        Those rows must still appear under the country. A previously saved city
        stays in the <select> only when it matches the active country/state
        filter (otherwise cascade changes would keep the wrong city selected).
        """
        env = env or request.env
        City = env['res.city'].sudo()
        cities = City.browse()
        if state_id:
            cities = City.search([('state_id', '=', state_id)], order='name')
            if country_id:
                cities |= City.search([
                    ('country_id', '=', country_id),
                    ('state_id', '=', False),
                ], order='name')
        elif country_id:
            cities = City.search([('country_id', '=', country_id)], order='name')
        if selected_id:
            selected = City.browse(selected_id).exists()
            if selected:
                compatible = True
                if (
                    state_id
                    and selected.state_id
                    and selected.state_id.id != state_id
                ):
                    compatible = False
                if (
                    country_id
                    and selected.country_id
                    and selected.country_id.id != country_id
                ):
                    compatible = False
                if compatible:
                    cities |= selected
        return cities.sorted(key=lambda city: (city.name or '').lower())

    def _compatible_state_id(self, state_id, country_id, env=None):
        """Drop a state that does not belong to the selected country."""
        if not state_id:
            return False
        env = env or request.env
        state = env['res.country.state'].sudo().browse(state_id).exists()
        if not state:
            return False
        if country_id and state.country_id.id != country_id:
            return False
        return state.id

    def _catalogs(self, applicant, post=None):
        post = post or {}
        env = request.env
        country_id = self._parse_int(post.get('bo_hiring_contract_country_id')) or (
            applicant.bo_hiring_contract_country_id.id
            or env['res.country'].sudo().search([('code', '=', 'CO')], limit=1).id
        )
        state_id = self._compatible_state_id(
            self._parse_int(post.get('bo_hiring_contract_state_id'))
            or applicant.bo_hiring_contract_state_id.id,
            country_id,
        )
        city_id = self._parse_int(post.get('bo_hiring_contract_city_id')) or (
            applicant.bo_hiring_contract_city_id.id
        )
        birth_country_id = self._parse_int(
            post.get('bo_hiring_contract_country_of_birth_id')
        ) or (
            applicant.bo_hiring_contract_country_of_birth_id.id or country_id
        )
        birth_state_id = self._compatible_state_id(
            self._parse_int(post.get('bo_hiring_contract_state_of_birth_id'))
            or applicant.bo_hiring_contract_state_of_birth_id.id,
            birth_country_id,
        )
        birth_city_id = self._parse_int(
            post.get('bo_hiring_contract_city_of_birth_id')
        ) or applicant.bo_hiring_contract_city_of_birth_id.id

        Partner = env['res.partner'].sudo()
        Bank = env['res.partner.bank']
        acc_types = []
        if 'type' in Bank._fields and Bank._fields['type'].selection:
            acc_types = Bank._fields['type'].selection
        else:
            acc_types = [('savings', _('Savings')), ('current', _('Current'))]

        def partners_flag(flag):
            if flag not in Partner._fields:
                return Partner.browse()
            return Partner.search([(flag, '=', True)], order='name')

        IdentType = env['l10n_latam.identification.type'].sudo()
        ident_order = 'name'
        if 'sequence' in IdentType._fields:
            ident_order = 'sequence, name'

        return {
            'countries': env['res.country'].sudo().search([], order='name'),
            'states': self._state_records(
                country_id=country_id,
                selected_id=state_id,
            ),
            'cities': self._city_records(
                state_id=state_id,
                country_id=country_id,
                selected_id=city_id,
            ),
            'birth_states': self._state_records(
                country_id=birth_country_id,
                selected_id=birth_state_id,
            ),
            'birth_cities': self._city_records(
                state_id=birth_state_id,
                country_id=birth_country_id,
                selected_id=birth_city_id,
            ),
            'identification_types': IdentType.search([], order=ident_order),
            'eps_partners': partners_flag('is_eps'),
            'pension_partners': partners_flag('is_afp'),
            'arl_partners': partners_flag('is_arl'),
            'cesantias_partners': partners_flag('is_found_layoffs'),
            'banks': env['res.bank'].sudo().search([], order='name'),
            'acc_types': acc_types,
        }

    def _form_defaults(self, applicant):
        def mid(record):
            return str(record.id) if record else ''

        return {
            'bo_hiring_contract_full_name': applicant.bo_hiring_contract_full_name
                or applicant.partner_name or '',
            'bo_hiring_contract_identification_type_id': mid(
                applicant.bo_hiring_contract_identification_type_id
            ),
            'bo_hiring_contract_identification': (
                applicant.bo_hiring_contract_identification or ''
            ),
            'bo_hiring_contract_phone': (
                applicant.bo_hiring_contract_phone or applicant.partner_phone or ''
            ),
            'bo_hiring_contract_email': (
                applicant.bo_hiring_contract_email or applicant.email_from or ''
            ),
            'bo_hiring_contract_country_id': mid(applicant.bo_hiring_contract_country_id),
            'bo_hiring_contract_state_id': mid(applicant.bo_hiring_contract_state_id),
            'bo_hiring_contract_city_id': mid(applicant.bo_hiring_contract_city_id),
            'bo_hiring_contract_zip': applicant.bo_hiring_contract_zip or '',
            'bo_hiring_contract_street': applicant.bo_hiring_contract_street or '',
            'bo_hiring_contract_nationality_id': mid(
                applicant.bo_hiring_contract_nationality_id
            ),
            'bo_hiring_contract_birthday': (
                fields.Date.to_string(applicant.bo_hiring_contract_birthday)
                if applicant.bo_hiring_contract_birthday else ''
            ),
            'bo_hiring_contract_country_of_birth_id': mid(
                applicant.bo_hiring_contract_country_of_birth_id
            ),
            'bo_hiring_contract_state_of_birth_id': mid(
                applicant.bo_hiring_contract_state_of_birth_id
            ),
            'bo_hiring_contract_city_of_birth_id': mid(
                applicant.bo_hiring_contract_city_of_birth_id
            ),
            'bo_hiring_contract_eps_id': mid(applicant.bo_hiring_contract_eps_id),
            'bo_hiring_contract_pension_fund_id': mid(
                applicant.bo_hiring_contract_pension_fund_id
            ),
            'bo_hiring_contract_arl_id': mid(applicant.bo_hiring_contract_arl_id),
            'bo_hiring_contract_cesantias_id': mid(
                applicant.bo_hiring_contract_cesantias_id
            ),
            'bo_hiring_contract_bank_id': mid(applicant.bo_hiring_contract_bank_id),
            'bo_hiring_contract_acc_type': applicant.bo_hiring_contract_acc_type or '',
            'bo_hiring_contract_acc_number': applicant.bo_hiring_contract_acc_number or '',
            'bo_hiring_contract_acc_holder': (
                applicant.bo_hiring_contract_acc_holder
                or applicant.bo_hiring_contract_full_name
                or applicant.partner_name
                or ''
            ),
        }

    def _values_from_post(self, post):
        m2o = [
            'bo_hiring_contract_identification_type_id',
            'bo_hiring_contract_country_id',
            'bo_hiring_contract_state_id',
            'bo_hiring_contract_city_id',
            'bo_hiring_contract_nationality_id',
            'bo_hiring_contract_country_of_birth_id',
            'bo_hiring_contract_state_of_birth_id',
            'bo_hiring_contract_city_of_birth_id',
            'bo_hiring_contract_eps_id',
            'bo_hiring_contract_pension_fund_id',
            'bo_hiring_contract_arl_id',
            'bo_hiring_contract_cesantias_id',
            'bo_hiring_contract_bank_id',
        ]
        values = {
            'bo_hiring_contract_full_name': (post.get('bo_hiring_contract_full_name') or '').strip(),
            'bo_hiring_contract_identification': (
                post.get('bo_hiring_contract_identification') or ''
            ).strip(),
            'bo_hiring_contract_phone': (post.get('bo_hiring_contract_phone') or '').strip(),
            'bo_hiring_contract_email': (post.get('bo_hiring_contract_email') or '').strip(),
            'bo_hiring_contract_zip': (post.get('bo_hiring_contract_zip') or '').strip(),
            'bo_hiring_contract_street': (post.get('bo_hiring_contract_street') or '').strip(),
            'bo_hiring_contract_acc_type': (post.get('bo_hiring_contract_acc_type') or '').strip() or False,
            'bo_hiring_contract_acc_number': (
                post.get('bo_hiring_contract_acc_number') or ''
            ).strip(),
            'bo_hiring_contract_acc_holder': (
                post.get('bo_hiring_contract_acc_holder') or ''
            ).strip(),
            'bo_hiring_contract_birthday': self._parse_date(
                post.get('bo_hiring_contract_birthday')
            ),
        }
        for fname in m2o:
            values[fname] = self._parse_int(post.get(fname))
        return values

    @http.route(
        ['/hiring/contract/states'],
        type='json',
        auth='public',
        website=True,
        sitemap=False,
    )
    def hiring_contract_states(self, country_id=None, selected_id=None, **kwargs):
        """JSON catalog used by the public contract form state selects."""
        country_id = self._parse_int(country_id)
        selected_id = self._compatible_state_id(
            self._parse_int(selected_id),
            country_id,
        )
        states = self._state_records(
            country_id=country_id,
            selected_id=selected_id,
        )
        return {
            'states': [
                {
                    'id': state.id,
                    'name': state.name,
                    'country_id': state.country_id.id if state.country_id else False,
                }
                for state in states
            ],
        }

    @http.route(
        ['/hiring/contract/cities'],
        type='json',
        auth='public',
        website=True,
        sitemap=False,
    )
    def hiring_contract_cities(self, state_id=None, country_id=None, selected_id=None, **kwargs):
        """JSON catalog used by the public contract form city selects."""
        country_id = self._parse_int(country_id)
        state_id = self._compatible_state_id(self._parse_int(state_id), country_id)
        cities = self._city_records(
            state_id=state_id,
            country_id=country_id,
            selected_id=self._parse_int(selected_id),
        )
        return {
            'cities': [
                {
                    'id': city.id,
                    'name': city.name,
                    'state_id': city.state_id.id if city.state_id else False,
                }
                for city in cities
            ],
        }

    def _render_form(self, applicant, post=None, error=None, notice=None):
        post = post or self._form_defaults(applicant)
        birthday_max = fields.Date.to_string(
            applicant._bo_hiring_min_contract_birth_date()
        )
        values = {
            'applicant': applicant,
            'post': post,
            'error': error,
            'notice': notice,
            'token': applicant.bo_hiring_contract_access_token,
            'already_signed': bool(
                applicant.bo_hiring_contract_sign_request_id
                and applicant.bo_hiring_contract_sign_request_id.state == 'signed'
            ),
            'employee_created': applicant.bo_hiring_contract_employee_created,
            'birthday_max': birthday_max,
            'min_age': applicant.BO_HIRING_CONTRACT_MIN_AGE,
        }
        values.update(self._catalogs(applicant, post))
        return request.render('bo_hiring_automation.hiring_contract_form', values)

    @http.route(
        ['/hiring/contract/<string:token>'],
        type='http',
        auth='public',
        website=True,
        sitemap=False,
        csrf=True,
        methods=['GET', 'POST'],
    )
    def hiring_contract_form(self, token, **post):
        applicant = self._applicant_from_token(token)
        if request.httprequest.method == 'GET':
            return self._render_form(applicant)

        action = (post.get('action') or 'save').strip()
        values = self._values_from_post(post)
        try:
            missing = applicant._bo_hiring_save_contract_form_values(values)
        except (UserError, ValidationError) as exc:
            return self._render_form(applicant, post=post, error=str(exc))
        except Exception:
            _logger.exception('Contract form save failed for applicant %s', applicant.id)
            return self._render_form(
                applicant,
                post=post,
                error=_('The data could not be saved. Please try again.'),
            )

        if action != 'save_and_sign':
            if missing:
                return self._render_form(
                    applicant,
                    post=post,
                    error=_('Saved with missing fields: %s') % ', '.join(missing),
                )
            return self._render_form(
                applicant,
                post=self._form_defaults(applicant),
                notice=_('Your data was saved.'),
            )

        if missing:
            return self._render_form(
                applicant,
                post=post,
                error=_('Complete all required fields before signing: %s') % ', '.join(missing),
            )
        try:
            applicant.sudo()._bo_hiring_create_or_get_contract_sign_request()
            sign_url = applicant.sudo()._bo_hiring_contract_applicant_sign_url()
        except (UserError, ValidationError) as exc:
            return self._render_form(applicant, post=post, error=str(exc))
        except Exception as exc:
            _logger.exception(
                'Contract Sign request failed for applicant %s', applicant.id,
            )
            return self._render_form(
                applicant,
                post=post,
                error=_(
                    'The contract could not be prepared for signature. %(detail)s'
                ) % {'detail': str(exc) or exc.__class__.__name__},
            )
        if not sign_url:
            return self._render_form(
                applicant,
                post=post,
                error=_('The signature link is not available yet.'),
            )
        return request.redirect(sign_url)
