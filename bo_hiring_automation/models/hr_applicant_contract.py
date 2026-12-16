# -*- coding: utf-8 -*-

import base64
import logging
import secrets
from datetime import timedelta
from io import BytesIO
from urllib.parse import urljoin

from odoo import _, api, fields, models, Command
from odoo.exceptions import UserError, ValidationError

from .hiring_common import check_hiring_user

_logger = logging.getLogger(__name__)

# Apprenticeship term: 6 months of 30 days each.
BO_HIRING_APPRENTICE_MONTHS = 6
BO_HIRING_APPRENTICE_DAYS = BO_HIRING_APPRENTICE_MONTHS * 30


class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    # --- Contract invitation / Sign ---
    bo_hiring_contract_access_token = fields.Char(
        string='Contract form token',
        copy=False,
        index=True,
        readonly=True,
    )
    bo_hiring_contract_template_id = fields.Many2one(
        'sign.template',
        string='Contract Sign template',
        copy=False,
    )
    bo_hiring_contract_use_destiny = fields.Boolean(
        string='Use Destiny contract template',
        copy=False,
        help='When set, the Sign document is built from the Destiny indefinite '
             'contract letter after the applicant completes the form.',
    )
    bo_hiring_contract_signer_id = fields.Many2one(
        'res.users',
        string='Company contract signer',
        copy=False,
        domain="[('share', '=', False), ('active', '=', True)]",
    )
    bo_hiring_contract_sign_request_id = fields.Many2one(
        'sign.request',
        string='Contract Sign request',
        copy=False,
        readonly=True,
    )
    bo_hiring_contract_sent = fields.Boolean(
        string='Contract invitation sent',
        copy=False,
        readonly=True,
    )
    bo_hiring_contract_data_done = fields.Boolean(
        string='Contract data completed',
        copy=False,
        readonly=True,
    )
    bo_hiring_contract_employee_created = fields.Boolean(
        string='Employee created from contract',
        copy=False,
        readonly=True,
    )

    # --- Personal / contact (pre-employee) ---
    bo_hiring_contract_full_name = fields.Char(string='Full name', copy=False)
    bo_hiring_contract_identification_type_id = fields.Many2one(
        'l10n_latam.identification.type',
        string='Identification type',
        copy=False,
    )
    bo_hiring_contract_identification = fields.Char(
        string='Identification number',
        copy=False,
    )
    bo_hiring_contract_phone = fields.Char(string='Phone', copy=False)
    bo_hiring_contract_email = fields.Char(string='Email', copy=False)
    bo_hiring_contract_country_id = fields.Many2one(
        'res.country',
        string='Country',
        copy=False,
    )
    bo_hiring_contract_state_id = fields.Many2one(
        'res.country.state',
        string='State',
        domain="[('country_id', '=', bo_hiring_contract_country_id)]",
        copy=False,
    )
    bo_hiring_contract_city_id = fields.Many2one(
        'res.city',
        string='City',
        domain=(
            "[('country_id', '=', bo_hiring_contract_country_id),"
            " ('state_id', '=', bo_hiring_contract_state_id)]"
        ),
        copy=False,
    )
    bo_hiring_contract_zip = fields.Char(string='Zip', copy=False)
    bo_hiring_contract_street = fields.Char(string='Address', copy=False)
    bo_hiring_contract_nationality_id = fields.Many2one(
        'res.country',
        string='Nationality',
        copy=False,
    )
    bo_hiring_contract_birthday = fields.Date(string='Date of birth', copy=False)
    bo_hiring_contract_country_of_birth_id = fields.Many2one(
        'res.country',
        string='Country of birth',
        copy=False,
    )
    bo_hiring_contract_state_of_birth_id = fields.Many2one(
        'res.country.state',
        string='State of birth',
        domain="[('country_id', '=', bo_hiring_contract_country_of_birth_id)]",
        copy=False,
    )
    bo_hiring_contract_city_of_birth_id = fields.Many2one(
        'res.city',
        string='City of birth',
        domain=(
            "[('country_id', '=', bo_hiring_contract_country_of_birth_id),"
            " ('state_id', '=', bo_hiring_contract_state_of_birth_id)]"
        ),
        copy=False,
    )

    # --- Social security / funds (same domains as hr.employee in Destiny) ---
    bo_hiring_contract_eps_id = fields.Many2one(
        'res.partner',
        string='EPS',
        domain="[('is_eps', '=', True)]",
        copy=False,
    )
    bo_hiring_contract_pension_fund_id = fields.Many2one(
        'res.partner',
        string='Pension fund',
        domain="[('is_afp', '=', True)]",
        copy=False,
    )
    bo_hiring_contract_arl_id = fields.Many2one(
        'res.partner',
        string='ARL',
        domain="[('is_arl', '=', True)]",
        copy=False,
    )
    bo_hiring_contract_cesantias_id = fields.Many2one(
        'res.partner',
        string='Severance fund',
        domain="[('is_found_layoffs', '=', True)]",
        copy=False,
        help='Cesantías / found layoffs partner, same filter as on the employee.',
    )

    # --- Bank ---
    bo_hiring_contract_bank_id = fields.Many2one(
        'res.bank',
        string='Bank',
        copy=False,
    )
    bo_hiring_contract_acc_type = fields.Selection(
        selection='_bo_hiring_contract_acc_type_selection',
        string='Account type',
        copy=False,
    )
    bo_hiring_contract_acc_number = fields.Char(
        string='Bank account number',
        copy=False,
    )
    bo_hiring_contract_acc_holder = fields.Char(
        string='Account holder',
        copy=False,
    )

    # --- Backoffice contract terms (not filled from the portal) ---
    bo_hiring_contract_type_id = fields.Many2one(
        'hr.contract.type',
        string='Contract type',
        copy=False,
        help='Same contract type used on hr.contract (backoffice only).',
    )
    bo_hiring_contract_document_id = fields.Many2one(
        related='bo_hiring_contract_type_id.bo_hiring_document_id',
        string='Plantilla de contrato',
        readonly=False,
        help='Documento que se genera para este tipo. Se elige aquí, sin abrir el tipo de contrato.',
    )
    bo_hiring_allowed_document_ids = fields.Many2many(
        'bo.hiring.contract.document',
        string='Plantillas posibles',
        related='bo_hiring_contract_type_id.bo_hiring_available_document_ids',
        help='Plantillas que se pueden elegir según el tipo de contrato.',
    )
    bo_hiring_is_fixed_term = fields.Boolean(
        string='Fixed-term contract',
        compute='_compute_bo_hiring_is_fixed_term',
        help='True when the contract type name/code indicates a fixed term.',
    )
    bo_hiring_needs_end_date = fields.Boolean(
        string='Contract requires an end date',
        compute='_compute_bo_hiring_needs_end_date',
        help='Fixed-term and prestación de servicios contracts need an end date.',
    )
    bo_hiring_is_apprenticeship = fields.Boolean(
        string='Apprenticeship contract',
        compute='_compute_bo_hiring_needs_end_date',
        help='The end date is the start date plus 6 months of 30 days.',
    )
    bo_hiring_contract_end_date = fields.Date(
        string='Contract end date',
        copy=False,
        help='Required for fixed-term contracts before preparing the offer.',
    )
    bo_hiring_payment_day = fields.Selection(
        selection=[(str(day), str(day)) for day in range(1, 31)],
        string='Payment day',
        default='25',
        copy=False,
        help='Day of the month when wages are paid (shown on the offer letter).',
    )
    bo_hiring_worker_address = fields.Char(
        string='Worker address',
        copy=False,
        help='Address of the worker for the employment contract (backoffice only).',
    )
    bo_hiring_contract_partner = fields.Char(
        string='Partner',
        copy=False,
        help='Brand printed in the obra o labor contract, after "en la marca".',
    )
    bo_hiring_wage = fields.Float(
        string='Full wage',
        copy=False,
        help='Total monthly wage (same meaning as wage on hr.contract).',
    )
    bo_hiring_fix_wage_amount = fields.Float(
        string='Fixed wage',
        copy=False,
        tracking=True,
    )
    bo_hiring_fix_wage_perc = fields.Float(
        string='Fixed wage percentage',
        compute='_compute_bo_hiring_wage_percentages',
        store=True,
        digits=(3, 2),
    )
    bo_hiring_flex_wage_amount = fields.Float(
        string='Flexible wage',
        compute='_compute_bo_hiring_flex_wage_amount',
        store=True,
    )
    bo_hiring_flex_wage_perc = fields.Float(
        string='Flexible wage percentage',
        compute='_compute_bo_hiring_wage_percentages',
        store=True,
        digits=(3, 2),
    )
    bo_hiring_flex_wage_ids = fields.One2many(
        'bo.hiring.applicant.flex.wage',
        'applicant_id',
        string='Flexible wage details',
        copy=True,
    )

    @api.depends('bo_hiring_contract_type_id', 'bo_hiring_contract_type_id.name', 'bo_hiring_contract_type_id.code')
    def _compute_bo_hiring_is_fixed_term(self):
        for applicant in self:
            applicant.bo_hiring_is_fixed_term = applicant._bo_hiring_contract_type_is_fixed(
                applicant.bo_hiring_contract_type_id,
            )

    @api.depends(
        'bo_hiring_contract_type_id',
        'bo_hiring_contract_type_id.name',
        'bo_hiring_contract_type_id.code',
        'bo_hiring_contract_type_id.date_end_required',
        'bo_hiring_contract_type_id.bo_hiring_document_id',
        'bo_hiring_contract_type_id.bo_hiring_document_id.requires_end_date',
        'bo_hiring_contract_type_id.bo_hiring_document_id.code',
        'bo_hiring_contract_document_id',
        'bo_hiring_contract_document_id.requires_end_date',
        'bo_hiring_contract_document_id.code',
    )
    def _compute_bo_hiring_needs_end_date(self):
        for applicant in self:
            contract_type = applicant.bo_hiring_contract_type_id
            document = (
                applicant.bo_hiring_contract_document_id
                or contract_type.bo_hiring_document_id
            )
            is_apprentice = (
                applicant._bo_hiring_contract_document_kind() == 'apprenticeship'
            )
            applicant.bo_hiring_is_apprenticeship = is_apprentice
            if is_apprentice:
                applicant.bo_hiring_needs_end_date = False
                continue
            kind = applicant._bo_hiring_contract_document_kind()
            applicant.bo_hiring_needs_end_date = bool(
                applicant._bo_hiring_contract_type_is_fixed(contract_type)
                or contract_type.date_end_required
                or (document and document.requires_end_date)
                or kind in ('service', 'work_labor')
            )

    @api.constrains(
        'bo_hiring_contract_type_id',
        'bo_hiring_contract_end_date',
        'availability',
    )
    def _check_bo_hiring_contract_dates(self):
        """End date is required for these types and cannot precede the start date."""
        for applicant in self:
            if not applicant.bo_hiring_needs_end_date:
                continue
            start = applicant._bo_hiring_offer_start_date_set()
            end = applicant.bo_hiring_contract_end_date
            if not start or not end:
                raise ValidationError(_(
                    'The start date and the end date are required for this contract type.'
                ))
            if fields.Date.to_date(end) < fields.Date.to_date(start):
                raise ValidationError(_(
                    'The contract end date must be on or after the start date.'
                ))

    @api.model
    def _bo_hiring_contract_type_is_apprenticeship(self, contract_type):
        if not contract_type:
            return False
        document = contract_type.bo_hiring_document_id
        if document and document.code:
            return document.code == 'apprenticeship'
        return 'aprendiz' in self._bo_hiring_contract_type_text(contract_type)

    @api.model
    def _bo_hiring_apprentice_end_date(self, start):
        """End date of an apprenticeship: start plus 6 months of 30 days."""
        if not start:
            return False
        return fields.Date.to_date(start) + timedelta(days=BO_HIRING_APPRENTICE_DAYS)

    def _bo_hiring_apprentice_end_for_vals(self, vals):
        """Computed end date when the resulting type is an apprenticeship.

        Returns None when the contract type is not an apprenticeship, so the
        caller leaves a manually entered end date alone.
        """
        if 'bo_hiring_contract_type_id' in vals:
            contract_type = self.env['hr.contract.type'].browse(
                vals.get('bo_hiring_contract_type_id') or False
            )
        else:
            contract_type = self.bo_hiring_contract_type_id
        if not self._bo_hiring_contract_type_is_apprenticeship(contract_type):
            return None
        if 'availability' in vals:
            start = vals.get('availability')
        elif self:
            start = self._bo_hiring_offer_start_date_set()
        else:
            start = False
        if not start:
            return False
        return self._bo_hiring_apprentice_end_date(start)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            end = self._bo_hiring_apprentice_end_for_vals(vals)
            if end is not None:
                vals['bo_hiring_contract_end_date'] = end
        return super().create(vals_list)

    def write(self, vals):
        grouped = {}
        plain = self.browse()
        for applicant in self:
            end = applicant._bo_hiring_apprentice_end_for_vals(vals)
            if end is None:
                plain |= applicant
                continue
            grouped.setdefault(end or False, self.browse())
            grouped[end or False] |= applicant
        result = True
        if plain:
            result = super(HrApplicant, plain).write(vals) and result
        for end, applicants in grouped.items():
            end_vals = dict(vals)
            end_vals['bo_hiring_contract_end_date'] = end or False
            result = super(HrApplicant, applicants).write(end_vals) and result
        return result

    @api.onchange('bo_hiring_contract_type_id')
    def _onchange_bo_hiring_contract_document(self):
        """Show the type's template, suggesting one if empty or not possible for the type."""
        for applicant in self:
            contract_type = applicant.bo_hiring_contract_type_id
            if not contract_type:
                continue
            document = contract_type.bo_hiring_document_id
            if not document or document not in contract_type.bo_hiring_available_document_ids:
                applicant.bo_hiring_contract_document_id = (
                    contract_type._bo_hiring_suggested_document()
                )

    @api.onchange(
        'availability',
        'bo_hiring_contract_type_id',
        'bo_hiring_contract_document_id',
    )
    def _onchange_bo_hiring_apprentice_end_date(self):
        """Show the 180-day end date as soon as the contract becomes an apprenticeship."""
        for applicant in self:
            is_apprentice = (
                applicant._bo_hiring_contract_document_kind() == 'apprenticeship'
            )
            applicant.bo_hiring_is_apprenticeship = is_apprentice
            if not is_apprentice:
                continue
            start = applicant.availability
            applicant.bo_hiring_contract_end_date = (
                applicant._bo_hiring_apprentice_end_date(start) if start else False
            )

    def _bo_hiring_sync_apprentice_end_dates(self):
        """Store start + 6 months of 30 days on apprenticeship applicants."""
        for applicant in self:
            if applicant._bo_hiring_contract_document_kind() != 'apprenticeship':
                continue
            start = (
                applicant._bo_hiring_offer_start_date_set()
                if hasattr(applicant, '_bo_hiring_offer_start_date_set')
                else applicant.availability
            )
            end = applicant._bo_hiring_apprentice_end_date(start) if start else False
            if applicant.bo_hiring_contract_end_date == end:
                continue
            super(HrApplicant, applicant).write({
                'bo_hiring_contract_end_date': end or False,
            })

    @api.model
    def _bo_hiring_contract_type_is_fixed(self, contract_type):
        """Detect fixed-term types by name/code (fijo / fixed / determinado)."""
        if not contract_type:
            return False
        blob = '%s %s' % (contract_type.name or '', contract_type.code or '')
        try:
            import unicodedata
            text = unicodedata.normalize('NFKD', blob).encode('ascii', 'ignore').decode()
        except Exception:
            text = blob
        text = text.lower()
        if 'indefin' in text:
            return False
        return any(
            token in text
            for token in ('fijo', 'fixed', 'determinado', 'definite', 'temporal')
        )

    @api.depends('bo_hiring_flex_wage_ids.amount')
    def _compute_bo_hiring_flex_wage_amount(self):
        for rec in self:
            rec.bo_hiring_flex_wage_amount = sum(
                rec.bo_hiring_flex_wage_ids.mapped('amount')
            )

    @api.depends('bo_hiring_wage', 'bo_hiring_fix_wage_amount', 'bo_hiring_flex_wage_amount')
    def _compute_bo_hiring_wage_percentages(self):
        for rec in self:
            wage = rec.bo_hiring_wage or 0.0
            if wage:
                rec.bo_hiring_fix_wage_perc = round(
                    rec.bo_hiring_fix_wage_amount / wage * 100, 2
                )
                rec.bo_hiring_flex_wage_perc = round(
                    rec.bo_hiring_flex_wage_amount / wage * 100, 2
                )
            else:
                rec.bo_hiring_fix_wage_perc = 0.0
                rec.bo_hiring_flex_wage_perc = 0.0

    @api.onchange('bo_hiring_fix_wage_amount', 'bo_hiring_wage')
    def _onchange_bo_hiring_fix_wage_amount(self):
        """Auto-adjust flexible wage lines like hr.contract.onchage_fix_wage_amount.

        Only create/update distribution lines when flexible amount > 0
        (total wage != fixed wage). If they are equal, clear the lines.
        """
        if not (self.bo_hiring_wage > 0 and self.bo_hiring_fix_wage_amount > 0):
            return
        flex_amount = self.bo_hiring_wage - self.bo_hiring_fix_wage_amount
        if flex_amount < 0:
            raise ValidationError(_(
                'Fixed wage cannot exceed the full wage.'
            ))
        # No flexible portion: do not keep a rule line with amount 0.
        if not flex_amount:
            self.bo_hiring_flex_wage_ids = [(5, 0, 0)]
            return
        SalaryRule = self.env['hr.salary.rule']
        domain = [('is_flex', '=', True)]
        if 'autocomplete_flex' in SalaryRule._fields:
            domain = [
                '|',
                ('autocomplete_flex', '=', True),
                ('is_flex', '=', True),
            ]
        salary_rule = SalaryRule.search(domain, limit=1)
        if not salary_rule:
            return
        if self.bo_hiring_flex_wage_ids:
            self.bo_hiring_flex_wage_ids[0].salary_rule_id = salary_rule.id
            self.bo_hiring_flex_wage_ids[0].amount = flex_amount
        else:
            self.bo_hiring_flex_wage_ids = [(0, 0, {
                'salary_rule_id': salary_rule.id,
                'amount': flex_amount,
            })]

    @api.onchange('bo_hiring_flex_wage_ids')
    def _onchange_bo_hiring_flex_wage_ids(self):
        flex_total = sum(self.bo_hiring_flex_wage_ids.mapped('amount'))
        if flex_total:
            for flex in self.bo_hiring_flex_wage_ids:
                flex.percentage = flex.amount / flex_total * 100

    @api.model
    def _bo_hiring_contract_acc_type_selection(self):
        Bank = self.env['res.partner.bank']
        if 'type' in Bank._fields and Bank._fields['type'].selection:
            return Bank._fields['type'].selection
        return [('savings', _('Savings')), ('current', _('Current'))]

    def action_bo_hiring_send_contract(self):
        """Open the send-contract wizard (optional template + company signer)."""
        check_hiring_user(self.env)
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Contract'),
            'res_model': 'bo.hiring.send.contract.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_applicant_id': self.id,
                'default_choose_template_manually': False,
                'default_template_id': False,
                'default_signer_user_id': (
                    self.bo_hiring_contract_signer_id.id
                    or self.env.user.id
                ),
            },
        }

    def _bo_hiring_ensure_contract_token(self):
        self.ensure_one()
        if not self.bo_hiring_contract_access_token:
            self.sudo().write({
                'bo_hiring_contract_access_token': secrets.token_urlsafe(32),
            })
        return self.bo_hiring_contract_access_token

    def _bo_hiring_contract_form_url(self):
        self.ensure_one()
        token = self._bo_hiring_ensure_contract_token()
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        return urljoin(base + '/', 'hiring/contract/%s' % token)

    def _bo_hiring_contract_required_fields(self):
        return [
            'bo_hiring_contract_full_name',
            'bo_hiring_contract_identification_type_id',
            'bo_hiring_contract_identification',
            'bo_hiring_contract_phone',
            'bo_hiring_contract_email',
            'bo_hiring_contract_country_id',
            'bo_hiring_contract_state_id',
            'bo_hiring_contract_city_id',
            'bo_hiring_contract_zip',
            'bo_hiring_contract_street',
            'bo_hiring_contract_nationality_id',
            'bo_hiring_contract_birthday',
            'bo_hiring_contract_country_of_birth_id',
            'bo_hiring_contract_state_of_birth_id',
            'bo_hiring_contract_city_of_birth_id',
            'bo_hiring_contract_eps_id',
            'bo_hiring_contract_pension_fund_id',
            'bo_hiring_contract_arl_id',
            'bo_hiring_contract_cesantias_id',
            'bo_hiring_contract_bank_id',
            'bo_hiring_contract_acc_type',
            'bo_hiring_contract_acc_number',
        ]

    def _bo_hiring_contract_missing_fields(self):
        self.ensure_one()
        missing = []
        for fname in self._bo_hiring_contract_required_fields():
            if not self[fname]:
                missing.append(self._fields[fname].string)
        return missing

    BO_HIRING_CONTRACT_MIN_AGE = 16

    @api.model
    def _bo_hiring_min_contract_birth_date(self, today=None):
        """Latest allowed date of birth for the minimum hiring age."""
        today = fields.Date.to_date(today or fields.Date.context_today(self))
        try:
            return today.replace(year=today.year - self.BO_HIRING_CONTRACT_MIN_AGE)
        except ValueError:
            # 29 Feb when the target year is not a leap year.
            return today.replace(
                year=today.year - self.BO_HIRING_CONTRACT_MIN_AGE,
                day=28,
            )

    def _bo_hiring_assert_contract_birthday(self, birthday=None):
        """Reject applicants younger than the configured minimum age."""
        for applicant in self:
            value = birthday if birthday is not None else applicant.bo_hiring_contract_birthday
            if not value:
                continue
            birth_date = fields.Date.to_date(value)
            if birth_date > applicant._bo_hiring_min_contract_birth_date():
                raise UserError(_(
                    'The date of birth is invalid: the applicant must be at least '
                    '%s years old.'
                ) % self.BO_HIRING_CONTRACT_MIN_AGE)

    @api.constrains('bo_hiring_contract_birthday')
    def _check_bo_hiring_contract_birthday(self):
        self._bo_hiring_assert_contract_birthday()

    def _bo_hiring_align_contract_city_state(self, values):
        """Keep city/state/country consistent so cities remain visible after reload."""
        City = self.env['res.city'].sudo()
        pairs = (
            (
                'bo_hiring_contract_city_id',
                'bo_hiring_contract_state_id',
                'bo_hiring_contract_country_id',
            ),
            (
                'bo_hiring_contract_city_of_birth_id',
                'bo_hiring_contract_state_of_birth_id',
                'bo_hiring_contract_country_of_birth_id',
            ),
        )
        for city_fname, state_fname, country_fname in pairs:
            city_id = values.get(city_fname)
            if not city_id:
                # Do not wipe a previously saved city when the select posts empty
                # because the option was missing from a filtered list.
                if self[city_fname] and city_fname in values and not values.get(city_fname):
                    values[city_fname] = self[city_fname].id
                    city_id = values[city_fname]
                else:
                    continue
            city = City.browse(city_id).exists()
            if not city:
                continue
            if city.state_id and not values.get(state_fname):
                values[state_fname] = city.state_id.id
            if city.country_id and not values.get(country_fname):
                values[country_fname] = city.country_id.id
        return values

    def _bo_hiring_save_contract_form_values(self, values):
        """Persist public form values on the applicant."""
        self.ensure_one()
        allowed = set(self._bo_hiring_contract_required_fields()) | {
            'bo_hiring_contract_acc_holder',
        }
        vals = {key: value for key, value in values.items() if key in allowed}
        vals = self._bo_hiring_align_contract_city_state(vals)
        if 'bo_hiring_contract_birthday' in vals:
            self._bo_hiring_assert_contract_birthday(vals.get('bo_hiring_contract_birthday'))
        self.sudo().write(vals)
        missing = self._bo_hiring_contract_missing_fields()
        sync_vals = {
            'bo_hiring_contract_data_done': not missing,
        }
        if self.bo_hiring_contract_email:
            sync_vals['email_from'] = self.bo_hiring_contract_email
        if self.bo_hiring_contract_full_name:
            sync_vals['partner_name'] = self.bo_hiring_contract_full_name
        if self.bo_hiring_contract_phone:
            sync_vals['partner_phone'] = self.bo_hiring_contract_phone
        self.sudo().write(sync_vals)
        return missing

    def _bo_hiring_ensure_contract_partner(self):
        self.ensure_one()
        partner = self.partner_id
        Partner = self.env['res.partner'].sudo()
        vals = {
            'name': self.bo_hiring_contract_full_name or self.partner_name or partner.name,
            'email': self.bo_hiring_contract_email or self.email_from or partner.email,
            'phone': self.bo_hiring_contract_phone or self.partner_phone or partner.phone,
            'street': self.bo_hiring_contract_street or partner.street,
            'zip': self.bo_hiring_contract_zip or partner.zip,
            'country_id': self.bo_hiring_contract_country_id.id or partner.country_id.id,
            'state_id': self.bo_hiring_contract_state_id.id or partner.state_id.id,
            'city': (
                self.bo_hiring_contract_city_id.name
                if self.bo_hiring_contract_city_id
                else partner.city
            ),
            'vat': self.bo_hiring_contract_identification or partner.vat,
        }
        if 'city_id' in Partner._fields and self.bo_hiring_contract_city_id:
            vals['city_id'] = self.bo_hiring_contract_city_id.id
        if 'l10n_latam_identification_type_id' in Partner._fields and self.bo_hiring_contract_identification_type_id:
            vals['l10n_latam_identification_type_id'] = (
                self.bo_hiring_contract_identification_type_id.id
            )
        if partner:
            partner.write(vals)
        else:
            partner = Partner.create(vals)
            self.sudo().write({'partner_id': partner.id})
        return partner

    def _bo_hiring_ensure_contract_bank(self, partner):
        self.ensure_one()
        if not self.bo_hiring_contract_acc_number or not partner:
            return self.env['res.partner.bank']
        Bank = self.env['res.partner.bank'].sudo()
        bank = Bank.search([
            ('partner_id', '=', partner.id),
            ('acc_number', '=', self.bo_hiring_contract_acc_number),
        ], limit=1)
        vals = {
            'partner_id': partner.id,
            'acc_number': self.bo_hiring_contract_acc_number,
            'bank_id': self.bo_hiring_contract_bank_id.id or False,
            'acc_holder_name': (
                self.bo_hiring_contract_acc_holder
                or self.bo_hiring_contract_full_name
                or partner.name
            ),
        }
        if 'type' in Bank._fields and self.bo_hiring_contract_acc_type:
            vals['type'] = self.bo_hiring_contract_acc_type
        if bank:
            bank.write(vals)
        else:
            bank = Bank.create(vals)
        return bank

    def _bo_hiring_contract_company(self):
        """Company printed on the contract, resolved when the document is generated.

        The department company wins, then the job company, then the company
        active in the session. The company stored on the applicant is left
        aside: it does not follow a later change on the job or the department.
        """
        self.ensure_one()
        company = self.env['res.company']
        department = self.department_id
        if department and department.company_id:
            company = department.company_id
        elif self.job_id and self.job_id.company_id:
            company = self.job_id.company_id
        if not company:
            company = self.env.company
        return company.sudo()

    def _bo_hiring_contract_company_logo_uri(self, company):
        """Data URI of the contract company logo, safe to embed in the PDF.

        The web client often has only the file size in cache. The image is
        read again here. A size label such as "12.5 Kb" is ignored.
        """
        if not company:
            return ''
        company = company.sudo().with_context(bin_size=False)
        sources = []
        if company.partner_id:
            sources.append(company.partner_id.with_context(bin_size=False).image_1920)
        sources.append(company.logo)
        if 'logo_web' in company._fields:
            sources.append(company.with_context(bin_size=False).logo_web)
        for logo in sources:
            uri = self._bo_hiring_logo_to_data_uri(logo)
            if uri:
                return uri
        return ''

    @api.model
    def _bo_hiring_logo_to_data_uri(self, logo):
        if not logo:
            return ''
        if isinstance(logo, str):
            raw = logo.strip()
            if raw.startswith('data:image'):
                return raw
            if ' ' in raw[:16]:
                return ''
            logo = raw.encode()
        if isinstance(logo, memoryview):
            logo = bytes(logo)
        if not isinstance(logo, (bytes, bytearray)) or len(logo) < 64:
            return ''
        try:
            from odoo.tools.image import image_data_uri
            return image_data_uri(bytes(logo))
        except Exception:
            _logger.exception('Could not build the contract company logo')
            return ''

    def _bo_hiring_company_legal_representative(self):
        """Hiring legal representative contact configured on the company."""
        self.ensure_one()
        company = self._bo_hiring_contract_company()
        representative = company.bo_hiring_legal_representative_id
        if not representative:
            raise UserError(_(
                'Set the Hiring Legal Representative (contact) on company '
                '"%(company)s": Settings → Companies → open the company → '
                'field "Hiring Legal Representative".'
            ) % {'company': company.display_name})
        return representative

    def _bo_hiring_legal_representative_vat(self, representative):
        """Document/VAT of the hiring legal representative contact."""
        vat = representative.vat or ''
        return vat.strip()

    def _bo_hiring_company_address(self, company):
        parts = [
            company.street or '',
            company.street2 or '',
            company.city or '',
            company.state_id.name if company.state_id else '',
        ]
        return ', '.join(part for part in parts if part)

    def _bo_hiring_worker_address(self):
        self.ensure_one()
        parts = [
            self.bo_hiring_contract_street or '',
            self.bo_hiring_contract_city_id.name
            if self.bo_hiring_contract_city_id else '',
            self.bo_hiring_contract_state_id.name
            if self.bo_hiring_contract_state_id else '',
            self.bo_hiring_contract_country_id.name
            if self.bo_hiring_contract_country_id else '',
        ]
        return ', '.join(part for part in parts if part)

    def _bo_hiring_smmlv_amount(self, company):
        if 'smmlv_value' in company._fields and company.smmlv_value:
            return float(company.smmlv_value)
        params = self.env['ir.config_parameter'].sudo()
        raw = params.get_param('bo_supplier_automation.smmlv_amount', '0')
        try:
            return float(raw or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _bo_hiring_transport_allowance_amount(self, company, wage_total):
        """Return monthly transport allowance when wage < 2 SMMLV."""
        smmlv = self._bo_hiring_smmlv_amount(company)
        if not smmlv or wage_total >= (2.0 * smmlv):
            return 0.0
        if 'stm_value' in company._fields and company.stm_value:
            return float(company.stm_value)
        return 0.0

    def _bo_hiring_amount_to_words_cop(self, amount):
        value = int(round(float(amount or 0.0)))
        try:
            from num2words import num2words
            words = num2words(value, lang='es').upper()
        except Exception:
            words = str(value)
        return '%s PESOS COLOMBIANOS' % words

    def _bo_hiring_work_labor_salary_lines(self):
        """Salario fijo plus one row per flexible salary item.

        The obra o labor header grows with these rows. Each flexible row uses
        the salary rule name and its amount.
        """
        self.ensure_one()
        flex_lines = self._bo_hiring_contract_flex_lines()
        fixed = float(self.bo_hiring_fix_wage_amount or 0.0)
        if not fixed and not flex_lines:
            fixed = float(self.bo_hiring_wage or 0.0)
        lines = [{
            'name': _('Salario fijo'),
            'amount': self._bo_hiring_format_money_cop(fixed),
        }]
        lines.extend(flex_lines)
        return lines

    def _bo_hiring_work_labor_placeholders(self):
        """Filled blanks of the obra o labor letter."""
        self.ensure_one()
        months_es = (
            '', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
            'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
        )

        def _parts(value):
            if not value:
                return {'day': '____', 'month': '________', 'year': '____'}
            day = fields.Date.to_date(value)
            return {
                'day': str(day.day),
                'month': months_es[day.month],
                'year': str(day.year),
            }

        start = (
            self._bo_hiring_offer_start_date_set()
            if hasattr(self, '_bo_hiring_offer_start_date_set') else False
        )
        end = self.bo_hiring_contract_end_date
        sign_parts = _parts(fields.Date.context_today(self))
        blank = '____________________'
        return {
            'start_label': (
                self._bo_hiring_format_date_es(start) if start else blank
            ),
            'end_label': (
                self._bo_hiring_format_date_es(end) if end else blank
            ),
            'payment_day': self.bo_hiring_payment_day or '25',
            'salary_lines': self._bo_hiring_work_labor_salary_lines(),
            'job_for_clause': self.job_id.name or '___________',
            'brand_name': (self.bo_hiring_contract_partner or '').strip() or '___________',
            'sign_day': sign_parts['day'],
            'sign_month': sign_parts['month'],
            'sign_year': sign_parts['year'],
        }

    def _bo_hiring_contract_flex_lines(self):
        self.ensure_one()
        lines = []
        for flex in self.bo_hiring_flex_wage_ids:
            name = (
                flex.salary_rule_id.name
                if flex.salary_rule_id
                else (flex.description or _('Flexible wage'))
            )
            lines.append({
                'name': name,
                'amount': self._bo_hiring_format_money_cop(flex.amount),
                'amount_raw': float(flex.amount or 0.0),
            })
        return lines

    def _bo_hiring_contract_letter_values(self):
        """Values for the Destiny indefinite contract QWeb letter."""
        self.ensure_one()
        company = self._bo_hiring_contract_company()
        representative = self._bo_hiring_company_legal_representative()
        wage_total = float(self.bo_hiring_wage or 0.0)
        wage_fixed = float(self.bo_hiring_fix_wage_amount or 0.0) or wage_total
        flex_amount = float(self.bo_hiring_flex_wage_amount or 0.0)
        flex_lines = self._bo_hiring_contract_flex_lines()
        show_flex = bool(flex_amount) and bool(flex_lines)
        transport = self._bo_hiring_transport_allowance_amount(company, wage_total)
        start_date = False
        if hasattr(self, '_bo_hiring_offer_start_date'):
            start_date = self._bo_hiring_offer_start_date()
        if start_date:
            start_date = fields.Date.to_string(start_date)
        else:
            start_date = ''
        format_money = (
            self._bo_hiring_format_money_cop
            if hasattr(self, '_bo_hiring_format_money_cop')
            else (lambda amount: '$ %s' % int(round(float(amount or 0.0))))
        )
        return {
            'company_name': company.name or '',
            'company_vat': company.vat or '',
            'company_address': self._bo_hiring_company_address(company),
            'legal_rep_name': representative.name or '',
            'legal_rep_vat': self._bo_hiring_legal_representative_vat(representative),
            'worker_name': (
                self.bo_hiring_contract_full_name
                or self.partner_name
                or self.display_name
                or ''
            ),
            'worker_identification': self.bo_hiring_contract_identification or '',
            'worker_address': self._bo_hiring_worker_address(),
            'start_date': start_date,
            'job_name': self.job_id.name or '',
            'wage_fixed': format_money(wage_fixed),
            'wage_fixed_raw': wage_fixed,
            'wage_fixed_words': self._bo_hiring_amount_to_words_cop(wage_fixed),
            'show_transport_allowance': bool(transport),
            'transport_allowance': format_money(transport) if transport else '',
            'show_flex_benefits': show_flex,
            'flex_total': format_money(flex_amount) if show_flex else '',
            'flex_total_raw': flex_amount,
            'flex_total_words': (
                self._bo_hiring_amount_to_words_cop(flex_amount) if show_flex else ''
            ),
            'flex_lines': flex_lines,
            'fix_wage_perc': self.bo_hiring_fix_wage_perc or 0.0,
            'flex_wage_perc': self.bo_hiring_flex_wage_perc or 0.0,
            'city': company.city or 'Bogotá',
            'logo_data_uri': self._bo_hiring_offer_logo_data_uri(company),
        }

    @api.model
    def _bo_hiring_get_pdf_page_count_contract(self, pdf_datas_b64):
        try:
            from odoo.tools.pdf import PdfFileReader
        except ImportError:
            from odoo.tools.pdf import PdfReader as PdfFileReader
        reader = PdfFileReader(BytesIO(base64.b64decode(pdf_datas_b64)), strict=False)
        try:
            return reader.getNumPages()
        except Exception:
            try:
                return len(reader.pages)
            except Exception:
                return 1

    @api.model
    def _bo_hiring_contract_type_text(self, contract_type):
        """Accent-folded name and code of an hr.contract.type."""
        if not contract_type:
            return ''
        blob = '%s %s' % (contract_type.name or '', contract_type.code or '')
        try:
            import unicodedata
            text = unicodedata.normalize('NFKD', blob).encode('ascii', 'ignore').decode()
        except Exception:
            text = blob
        return text.lower()

    def _bo_hiring_selected_contract_document(self):
        """The contract template chosen on the applicant, not the type name."""
        self.ensure_one()
        document = self.bo_hiring_contract_document_id
        if document:
            return document
        contract_type = self.bo_hiring_contract_type_id
        if contract_type and contract_type.bo_hiring_document_id:
            return contract_type.bo_hiring_document_id
        return self.env['bo.hiring.contract.document']

    def _bo_hiring_contract_document_kind(self):
        """Which Destiny letter to render for this applicant.

        The selected contract template wins. If none is set, the type name
        still selects prestación de servicios, aprendizaje or obra o labor.
        """
        self.ensure_one()
        document = self._bo_hiring_selected_contract_document()
        if document and document.code:
            return document.code
        text = self._bo_hiring_contract_type_text(self.bo_hiring_contract_type_id)
        if 'aprendiz' in text:
            return 'apprenticeship'
        if 'prestacion' in text and 'servic' in text:
            return 'service'
        if 'obra' in text and 'labor' in text:
            return 'work_labor'
        return 'indefinite'

    def _bo_hiring_contract_report_xmlid(self):
        """Report of the selected contract template."""
        self.ensure_one()
        document = self._bo_hiring_selected_contract_document()
        if document and document.report_xmlid:
            return document.report_xmlid
        reports = {
            'service': 'bo_hiring_automation.action_report_bo_hiring_service_contract',
            'apprenticeship': 'bo_hiring_automation.action_report_bo_hiring_apprentice_contract',
            'work_labor': 'bo_hiring_automation.action_report_bo_hiring_work_labor_contract',
            'indefinite': 'bo_hiring_automation.action_report_bo_hiring_contract_letter',
        }
        return reports.get(
            self._bo_hiring_contract_document_kind(),
            reports['indefinite'],
        )

    @api.model
    def _bo_hiring_contract_duration_label(self, start, end):
        """Elapsed time from start to end as 'N meses y N días'."""
        from dateutil.relativedelta import relativedelta
        span = relativedelta(fields.Date.to_date(end), fields.Date.to_date(start))
        months = span.years * 12 + span.months
        days = span.days
        month_word = 'mes' if months == 1 else 'meses'
        day_word = 'día' if days == 1 else 'días'
        return '%s %s y %s %s' % (months, month_word, days, day_word)

    def _bo_hiring_service_contract_placeholders(self):
        """Filled blanks of the prestación de servicios letter."""
        self.ensure_one()
        months_es = (
            '', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
            'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
        )

        def _parts(value):
            if not value:
                return {'day': '____', 'month': '________', 'year': '____'}
            day = fields.Date.to_date(value)
            return {
                'day': str(day.day),
                'month': months_es[day.month],
                'year': str(day.year),
            }

        start = (
            self._bo_hiring_offer_start_date_set()
            if hasattr(self, '_bo_hiring_offer_start_date_set') else False
        )
        end = self.bo_hiring_contract_end_date
        start_parts = _parts(start)
        end_parts = _parts(end)
        sign_parts = _parts(fields.Date.context_today(self))
        if self.bo_hiring_needs_end_date:
            if not start or not end:
                raise UserError(_(
                    'The start date and the end date are required for this contract type.'
                ))
            if fields.Date.to_date(end) < fields.Date.to_date(start):
                raise UserError(_(
                    'The contract end date must be on or after the start date.'
                ))
        duration_label = (
            self._bo_hiring_contract_duration_label(start, end)
            if start and end else '________'
        )
        total = float(self.bo_hiring_wage or 0.0)
        fixed = float(self.bo_hiring_fix_wage_amount or 0.0)
        flex = float(self.bo_hiring_flex_wage_amount or 0.0)
        if not flex and total > fixed:
            flex = total - fixed
        if not total:
            total = fixed + flex

        def _money(amount):
            if not amount:
                return '$ ________', '________________'
            return (
                self._bo_hiring_format_money_cop(amount),
                self._bo_hiring_amount_to_words_cop(amount),
            )

        total_amount, total_words = _money(total)
        fixed_amount, fixed_words = _money(fixed)
        flex_amount, flex_words = _money(flex)
        document = self._bo_hiring_selected_contract_document()
        explicit_flex = float(self.bo_hiring_flex_wage_amount or 0.0)
        show_flex_benefits = (
            explicit_flex > 0
            and bool(document)
            and document.code == 'service'
        )
        return {
            'start_day': start_parts['day'],
            'start_month': start_parts['month'],
            'start_year': start_parts['year'],
            'end_day': end_parts['day'],
            'end_month': end_parts['month'],
            'end_year': end_parts['year'],
            'sign_day': sign_parts['day'],
            'sign_month': sign_parts['month'],
            'sign_year': sign_parts['year'],
            'duration_label': duration_label,
            'service_wage': total_amount,
            'service_wage_words': total_words,
            'fix_wage': fixed_amount,
            'fix_wage_words': fixed_words,
            'flex_wage': flex_amount,
            'flex_wage_words': flex_words,
            'show_flex_benefits': show_flex_benefits,
        }

    def _bo_hiring_apprentice_contract_placeholders(self):
        """Filled blanks of the apprenticeship letter."""
        self.ensure_one()
        months_es = (
            '', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
            'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
        )

        def _parts(value):
            if not value:
                return {'day': '____', 'month': '________', 'year': '____'}
            day = fields.Date.to_date(value)
            return {
                'day': str(day.day),
                'month': months_es[day.month],
                'year': str(day.year),
            }

        def _blank(value, empty='________________'):
            text = (value or '').strip()
            return text or empty

        start = (
            self._bo_hiring_offer_start_date_set()
            if hasattr(self, '_bo_hiring_offer_start_date_set') else False
        )
        if not start:
            raise UserError(_(
                'The start date is required for this contract type.'
            ))
        end = self._bo_hiring_apprentice_end_date(start)
        start_parts = _parts(start)
        end_parts = _parts(end)
        sign_parts = _parts(fields.Date.context_today(self))
        duration_label = '%s meses (%s días)' % (
            BO_HIRING_APPRENTICE_MONTHS,
            BO_HIRING_APPRENTICE_DAYS,
        )
        id_type = ''
        if self.bo_hiring_contract_identification_type_id:
            id_type = self.bo_hiring_contract_identification_type_id.name or ''
        identification = ' '.join(
            part for part in (
                id_type,
                self.bo_hiring_contract_identification or '',
            ) if part
        )
        birthday = self.bo_hiring_contract_birthday
        birthday_label = ''
        if birthday:
            day = fields.Date.to_date(birthday)
            birthday_label = '%s de %s de %s' % (
                day.day, months_es[day.month], day.year,
            )
        birth_place = ''
        if self.bo_hiring_contract_city_of_birth_id:
            birth_place = self.bo_hiring_contract_city_of_birth_id.name
        elif self.bo_hiring_contract_state_of_birth_id:
            birth_place = self.bo_hiring_contract_state_of_birth_id.name
        birth = ', '.join(part for part in (birth_place, birthday_label) if part)
        phone = self.bo_hiring_contract_phone or self.partner_phone or ''
        return {
            'start_day': start_parts['day'],
            'start_month': start_parts['month'],
            'start_year': start_parts['year'],
            'end_day': end_parts['day'],
            'end_month': end_parts['month'],
            'end_year': end_parts['year'],
            'sign_day': sign_parts['day'],
            'sign_month': sign_parts['month'],
            'sign_year': sign_parts['year'],
            'program_name': _blank(self.job_id.name),
            'program_duration': duration_label,
            'identification_label': _blank(identification),
            'birth_label': _blank(birth),
            'phone_label': _blank(phone),
        }

    def _bo_hiring_ensure_service_benefits_clause(self):
        """Hide additional benefits on the stored prestación de servicios letter.

        The clause stays in the database view until it is rewritten. Only the
        selected service template uses it, and only when there is a flex amount.
        """
        import re
        view = self.env.ref(
            'bo_hiring_automation.bo_hiring_service_contract',
            raise_if_not_found=False,
        )
        report_view = self.env.ref(
            'bo_hiring_automation.report_bo_hiring_service_contract',
            raise_if_not_found=False,
        )
        changed = False
        arch = view.arch or '' if view else ''
        distribuidos_inside = 't-if="show_flex_benefits"> distribuidos' in arch or (
            't-if="show_flex_benefits">' in arch
            and arch.find('distribuidos en una remuneración') > arch.find('t-if="show_flex_benefits">')
        )
        if view and 'distribuidos en una remuneración' in arch and not distribuidos_inside:
            updated, count = re.subn(
                r'distribuidos en una remuneración de\s*'
                r'<strong t-out="fix_wage_words"/>\s*\(\s*<t t-out="fix_wage"/>\s*\)\s*'
                r'(?:<t t-if="show_flex_benefits">\s*)?'
                r'y beneficios adicionales\s*<strong t-out="flex_wage_words"/>\s*'
                r'\(\s*<t t-out="flex_wage"/>\s*\)\s*(?:</t>)?',
                '<t t-if="show_flex_benefits"> distribuidos en una remuneración de '
                '<strong t-out="fix_wage_words"/> (<t t-out="fix_wage"/>) '
                'y beneficios adicionales <strong t-out="flex_wage_words"/> '
                '(<t t-out="flex_wage"/>)</t>',
                arch,
                count=1,
            )
            if count:
                view.sudo().write({'arch': updated})
                changed = True
        if report_view and 'show_flex_benefits' not in (report_view.arch or ''):
            needle = '<t t-set="flex_wage_words" t-value="extra[\'flex_wage_words\']"/>'
            arch = report_view.arch or ''
            if needle in arch:
                report_view.sudo().write({
                    'arch': arch.replace(
                        needle,
                        needle + '\n                            '
                        '<t t-set="show_flex_benefits" '
                        't-value="extra.get(\'show_flex_benefits\')"/>',
                        1,
                    ),
                })
                changed = True
        if changed:
            self.env.registry.clear_cache()

    def _register_hook(self):
        res = super()._register_hook()
        self._bo_hiring_ensure_service_benefits_clause()
        return res

    def _bo_hiring_contract_pdf_content(self):
        """Render the Destiny contract PDF for the selected template."""
        self.ensure_one()
        if self._bo_hiring_contract_document_kind() == 'service':
            self._bo_hiring_ensure_service_benefits_clause()
        report = self.env.ref(
            self._bo_hiring_contract_report_xmlid(),
            raise_if_not_found=False,
        )
        if not report:
            raise UserError(_(
                'The Destiny contract report is not installed. '
                'Update the Hiring Automation module.'
            ))
        try:
            pdf_content, _fmt = report.sudo().with_context(bin_size=False)._render_qweb_pdf(
                report.report_name,
                res_ids=self.ids,
            )
        except Exception as exc:
            _logger.exception(
                'Destiny contract PDF render failed for applicant %s', self.id,
            )
            raise UserError(_(
                'Could not generate the Destiny contract PDF: %s'
            ) % (str(exc) or exc.__class__.__name__)) from exc
        if not pdf_content:
            raise UserError(_('Could not generate the Destiny contract PDF.'))
        return self._bo_hiring_stamp_contract_logo(pdf_content)

    def _bo_hiring_stamp_contract_logo(self, pdf_content):
        """Draw the company logo on the top-right margin of every page.

        This wkhtmltopdf build ignores PDF headers, so a header image never
        shows. Stamping the margin leaves the contract text and the signature
        lines where they are.
        """
        self.ensure_one()
        raw = self._bo_hiring_contract_company_logo_bytes(
            self._bo_hiring_contract_company()
        )
        if not raw:
            return pdf_content
        try:
            from pypdf import PdfReader, PdfWriter
            from reportlab.lib.utils import ImageReader
            from reportlab.pdfgen import canvas
        except Exception:
            _logger.exception('PDF logo libraries are not available')
            return pdf_content
        try:
            image = ImageReader(BytesIO(raw))
            image_w, image_h = image.getSize()
        except Exception:
            _logger.exception('Contract company logo could not be read')
            return pdf_content
        if not image_w or not image_h:
            return pdf_content
        mm = 72.0 / 25.4
        # Fixed header slot. It stays inside the 28mm top margin, so the
        # title and the signature lines never move.
        box_w = 16.0 * mm
        box_h = 16.0 * mm
        right = 14.0 * mm
        top = 5.0 * mm
        try:
            reader = PdfReader(BytesIO(pdf_content))
            writer = PdfWriter()
            for page in reader.pages:
                page_w = float(page.mediabox.width)
                page_h = float(page.mediabox.height)
                packet = BytesIO()
                overlay = canvas.Canvas(packet, pagesize=(page_w, page_h))
                overlay.drawImage(
                    image,
                    page_w - right - box_w,
                    page_h - top - box_h,
                    width=box_w,
                    height=box_h,
                    mask='auto',
                    preserveAspectRatio=True,
                    anchor='ne',
                )
                overlay.save()
                packet.seek(0)
                page.merge_page(PdfReader(packet).pages[0])
                writer.add_page(page)
            out = BytesIO()
            writer.write(out)
            return out.getvalue()
        except Exception:
            _logger.exception(
                'Could not stamp the company logo on applicant %s', self.id,
            )
            return pdf_content

    def _bo_hiring_contract_company_logo_bytes(self, company):
        """Decoded image file for the contract company logo."""
        uri = self._bo_hiring_contract_company_logo_uri(company)
        if not uri or ',' not in uri:
            return b''
        try:
            return base64.b64decode(uri.split(',', 1)[1])
        except Exception:
            _logger.exception('Could not decode the contract company logo')
            return b''

    def _bo_hiring_create_contract_sign_template_from_letter(self):
        """Build Sign template from Destiny contract PDF (applicant then employer)."""
        self.ensure_one()
        if 'sign.template' not in self.env:
            raise UserError(_(
                'The Sign module is not installed. '
                'Install it to send the contract for signature.'
            ))
        # Portal form runs as public user; create Sign assets as sudo.
        Attachment = self.env['ir.attachment'].sudo()
        SignTemplate = self.env['sign.template'].sudo()
        SignItem = self.env['sign.item'].sudo()

        pdf_content = self._bo_hiring_contract_pdf_content()
        filename = _('Contract - %s.pdf') % (
            self.bo_hiring_contract_full_name
            or self.partner_name
            or self.display_name
            or self.id
        )
        datas = base64.b64encode(pdf_content)
        # Leave attachment unbound so Sign can take ownership cleanly.
        attachment = Attachment.create({
            'name': filename,
            'type': 'binary',
            'datas': datas,
            'mimetype': 'application/pdf',
        })
        try:
            template = SignTemplate.create({
                'attachment_id': attachment.id,
            })
        except UserError:
            raise
        except Exception as exc:
            _logger.exception(
                'Sign template create failed for applicant %s', self.id,
            )
            raise UserError(_(
                'Could not create the Sign template: %s'
            ) % (str(exc) or exc.__class__.__name__)) from exc

        role_employee = (
            self.env.ref('sign.sign_item_role_employee', raise_if_not_found=False)
            or self.env.ref('sign.sign_item_role_default', raise_if_not_found=False)
        )
        role_company = self.env.ref(
            'sign.sign_item_role_default', raise_if_not_found=False,
        )
        if not role_employee or not role_company:
            raise UserError(_(
                'Sign roles are missing. Check that the Sign module data is loaded.'
            ))
        if role_company == role_employee:
            extra = self.env['sign.item.role'].sudo().search(
                [('id', '!=', role_employee.id)], limit=1,
            )
            if not extra:
                raise UserError(_(
                    'Configure at least two Sign roles (employee and company).'
                ))
            role_company = extra
        signature_type = self.env.ref(
            'sign.sign_item_type_signature', raise_if_not_found=False,
        )
        if not signature_type:
            raise UserError(_('The Sign signature field type is missing.'))
        page = self._bo_hiring_get_pdf_page_count_contract(datas) or 1
        # Signature order: applicant (TRABAJADOR) first, employer second.
        # The printed block is: title → empty Sign slot → printed name/ID
        # (employer left / worker right). wkhtmltopdf "smart shrinking" rescales
        # the whole page when any line of the body is wider than the page, so
        # the underline moves from one contract to the next. Fixed fractions
        # cannot follow it: the Sign box is measured on the rendered PDF
        # instead. The constants are only the fallback when the PDF text
        # cannot be read.
        geometry = self._bo_hiring_contract_signature_geometry(pdf_content)
        if geometry:
            page = geometry['page']
        worker_box = (geometry or {}).get('right') or {
            'posX': 0.52, 'posY': 0.170, 'width': 0.36, 'height': 0.035,
        }
        employer_box = (geometry or {}).get('left') or {
            'posX': 0.08, 'posY': 0.170, 'width': 0.36, 'height': 0.035,
        }
        SignItem.create([
            dict(
                worker_box,
                template_id=template.id,
                type_id=signature_type.id,
                responsible_id=role_employee.id,
                page=page,
                alignment='left',
                name=' ',
            ),
            dict(
                employer_box,
                template_id=template.id,
                type_id=signature_type.id,
                responsible_id=role_company.id,
                page=page,
                alignment='left',
                name=' ',
            ),
        ])
        self._bo_hiring_add_apprentice_group_sign_item(
            template, pdf_content, role_employee,
        )
        return template

    def _bo_hiring_add_apprentice_group_sign_item(self, template, pdf_content, role):
        """Text fields filled by the apprentice when signing.

        The company does not have the SENA group number or the exact training
        program/area. Those blanks stay on the letter and the signer types
        them directly in Sign.
        """
        if self._bo_hiring_contract_document_kind() != 'apprenticeship':
            return
        text_type = self.env.ref(
            'sign.sign_item_type_text', raise_if_not_found=False,
        )
        if not text_type or not role:
            return
        SignItem = self.env['sign.item'].sudo()
        fields_to_add = [
            (
                _('Programa de formación'),
                self._bo_hiring_pdf_sign_box_after(
                    pdf_content, 'FORMACIÓN:', width_mm=90.0,
                ),
            ),
            (
                _('Ficha/Grupo'),
                self._bo_hiring_pdf_sign_box_after(
                    pdf_content, 'FICHA/GRUPO', width_mm=55.0,
                ),
            ),
            (
                _('Duración total del programa'),
                self._bo_hiring_pdf_sign_box_after(
                    pdf_content, 'PROGRAMA:', width_mm=55.0,
                ),
            ),
            (
                _('Área de formación'),
                self._bo_hiring_pdf_sign_box_between(
                    pdf_content, ('en', 'el', 'área', 'de'),
                ),
            ),
        ]
        for label, box in fields_to_add:
            if not box:
                _logger.warning(
                    'Apprentice field %s was not added on applicant %s',
                    label, self.id,
                )
                continue
            SignItem.create({
                'template_id': template.id,
                'type_id': text_type.id,
                'responsible_id': role.id,
                'required': True,
                'name': label,
                'alignment': 'left',
                'page': box['page'],
                'posX': box['posX'],
                'posY': box['posY'],
                'width': box['width'],
                'height': box['height'],
            })

    @api.model
    def _bo_hiring_pdf_pages_words(self, pdf_content):
        """Every word of the PDF with its box. Origin is top-left, in points.

        Returns [{'page': n, 'w': width, 'h': height, 'words': [...]}], or an
        empty list when pdftotext is not available or fails.
        """
        import subprocess
        import xml.etree.ElementTree as ET
        try:
            result = subprocess.run(
                ['pdftotext', '-bbox', '-', '-'],
                input=pdf_content,
                capture_output=True,
                check=False,
                timeout=20,
            )
            if result.returncode != 0 or not result.stdout:
                return []
            root = ET.fromstring(result.stdout)
        except Exception:
            _logger.exception('Could not read the contract PDF text')
            return []
        pages = []
        for element in root.iter():
            tag = element.tag.rsplit('}', 1)[-1]
            if tag == 'page':
                pages.append({
                    'page': len(pages) + 1,
                    'w': float(element.get('width') or 0),
                    'h': float(element.get('height') or 0),
                    'words': [],
                })
            elif tag == 'word' and pages:
                pages[-1]['words'].append({
                    'text': element.text or '',
                    'x0': float(element.get('xMin') or 0),
                    'y0': float(element.get('yMin') or 0),
                    'x1': float(element.get('xMax') or 0),
                    'y1': float(element.get('yMax') or 0),
                })
        return pages

    @api.model
    def _bo_hiring_contract_signature_geometry(self, pdf_content):
        """Sign boxes glued to the printed signature underline.

        Reads the title and the printed name of each column on the rendered
        PDF (the signature block is the lowest content of the last page) and
        derives where the underline is, whatever zoom wkhtmltopdf applied.
        Keep the millimetres in sync with bo_hiring_contract_signature_page:
        title 5.5mm + empty slot 18mm with border-bottom, then the name.

        Returns {'page', 'left', 'right'} with Sign fractions (origin
        top-left), or None when the block cannot be located.
        """
        mm = 72.0 / 25.4
        title_mm = 5.5
        slot_mm = 18.0
        pages = self._bo_hiring_pdf_pages_words(pdf_content)
        for page in reversed(pages):
            page_w = page['w']
            page_h = page['h']
            if page_w <= 0 or page_h <= 0:
                continue
            slots = []
            for x_min, x_max in ((0.0, page_w / 2.0), (page_w / 2.0, page_w)):
                slot = self._bo_hiring_signature_slot(
                    page['words'], x_min, x_max, mm, title_mm, slot_mm,
                )
                if not slot:
                    break
                slots.append(slot)
            if len(slots) != 2:
                continue
            left, right = slots
            # The underline is 90% of the column. Stay a bit inside of it.
            width = round(0.85 * (right['x0'] - left['x0']), 3)
            if width <= 0:
                continue
            result = {'page': page['page']}
            for key, slot in (('left', left), ('right', right)):
                # Wanted height, capped so the box never covers the title.
                height = min(0.035 * page_h, slot['line_y'] - slot['title_y1'] - 2.0)
                if height < 8.0:
                    break
                box_w = min(width, page_w - 8.0 - slot['x0'])
                result[key] = {
                    'posX': round(slot['x0'] / page_w, 4),
                    'posY': round((slot['line_y'] - 0.5 - height) / page_h, 4),
                    'width': round(box_w / page_w, 4),
                    'height': round(height / page_h, 4),
                }
            if 'left' in result and 'right' in result:
                return result
        _logger.warning(
            'Contract signature block not found in the PDF. '
            'Using fixed Sign box positions.',
        )
        return None

    @api.model
    def _bo_hiring_signature_slot(self, words, x_min, x_max, mm, title_mm, slot_mm):
        """Title line, name line and underline of one signature column."""
        column = sorted(
            (
                word for word in words
                if x_min <= (word['x0'] + word['x1']) / 2.0 < x_max
            ),
            key=lambda word: (word['y0'], word['x0']),
        )
        lines = []
        for word in column:
            height = word['y1'] - word['y0']
            if lines and abs(word['y0'] - lines[-1]['y0']) < 0.5 * height:
                line = lines[-1]
                line['y1'] = max(line['y1'], word['y1'])
                line['x0'] = min(line['x0'], word['x0'])
            else:
                lines.append({
                    'y0': word['y0'], 'y1': word['y1'], 'x0': word['x0'],
                })
        # Lowest big vertical gap = the empty Sign slot between title and name.
        # The name, ID and company lines under it are only a few points apart.
        for index in range(len(lines) - 1, 0, -1):
            title, name = lines[index - 1], lines[index]
            text_h = name['y1'] - name['y0']
            if text_h <= 0 or name['y0'] - title['y1'] <= 2.0 * text_h:
                continue
            # Title line top → name line top is title_mm + slot_mm of layout.
            zoom = (name['y0'] - title['y0']) / ((title_mm + slot_mm) * mm)
            if not 0.3 <= zoom <= 1.5:
                return None
            # The name sits centred in its line box; the underline is the top
            # of that box.
            half_leading = max((title_mm * mm * zoom - text_h) / 2.0, 0.0)
            return {
                'x0': name['x0'],
                'title_y1': title['y1'],
                'line_y': name['y0'] - half_leading,
            }
        return None

    @api.model
    def _bo_hiring_pdf_sign_box_after(self, pdf_content, label, width_mm=55.0):
        """Sign box sitting on the blank to the right of a PDF label.

        Coordinates are fractions of the page, origin at the top-left, which
        is how Sign places an item. Returns None when the label is not found.
        """
        word = self._bo_hiring_pdf_word_box(pdf_content, label)
        if not word:
            return None
        page_w = word['page_w']
        page_h = word['page_h']
        if page_w <= 0 or page_h <= 0:
            return None
        mm = 72.0 / 25.4
        x = word['x1'] + 4.0
        width = width_mm * mm
        if x + width > page_w - 12.0:
            width = page_w - 12.0 - x
        if width < 40.0:
            return None
        y = max(word['y0'] - 1.0, 0.0)
        height = max(word['y1'] - word['y0'] + 3.0, 11.0)
        return {
            'page': word['page'],
            'posX': round(x / page_w, 3),
            'posY': round(y / page_h, 3),
            'width': round(width / page_w, 3),
            'height': round(height / page_h, 3),
        }

    @api.model
    def _bo_hiring_pdf_sign_box_between(self, pdf_content, phrase_words, width_mm=70.0):
        """Sign box sitting on an inline blank right after ``phrase_words``.

        Handles both cases: the blank staying on the same line as the last
        word of ``phrase_words`` or wrapping to the start of the next line
        (e.g. inside a justified paragraph).
        """
        target = [w.lower() for w in phrase_words]
        n = len(target)
        if not n:
            return None
        mm = 72.0 / 25.4
        for page in self._bo_hiring_pdf_pages_words(pdf_content):
            page_w = page['w']
            page_h = page['h']
            words = page['words']
            if page_w <= 0 or page_h <= 0 or len(words) < n:
                continue
            left_margin = min(w['x0'] for w in words)
            for idx in range(len(words) - n + 1):
                chunk = [words[idx + j]['text'].lower() for j in range(n)]
                if chunk != target:
                    continue
                last = words[idx + n - 1]
                nxt = words[idx + n] if idx + n < len(words) else None
                if nxt and abs(nxt['y0'] - last['y0']) <= 6.0:
                    x0 = last['x1'] + 3.0
                    x1 = nxt['x0'] - 3.0
                    y0 = min(last['y0'], nxt['y0'])
                    y1 = max(last['y1'], nxt['y1'])
                elif nxt:
                    x0 = left_margin
                    x1 = nxt['x0'] - 3.0
                    y0 = nxt['y0']
                    y1 = nxt['y1']
                else:
                    x0 = last['x1'] + 3.0
                    x1 = min(x0 + width_mm * mm, page_w - 12.0)
                    y0 = last['y0']
                    y1 = last['y1']
                width = x1 - x0
                if width < 30.0:
                    width = min(width_mm * mm, page_w - 12.0 - x0)
                if width < 30.0:
                    return None
                y = max(y0 - 1.0, 0.0)
                height = max(y1 - y0 + 3.0, 11.0)
                return {
                    'page': page['page'],
                    'posX': round(x0 / page_w, 3),
                    'posY': round(y / page_h, 3),
                    'width': round(width / page_w, 3),
                    'height': round(height / page_h, 3),
                }
        return None

    @api.model
    def _bo_hiring_pdf_word_box(self, pdf_content, label):
        """Page box of the first word that contains label. Origin is top-left."""
        import subprocess
        import xml.etree.ElementTree as ET
        try:
            result = subprocess.run(
                ['pdftotext', '-bbox', '-', '-'],
                input=pdf_content,
                capture_output=True,
                check=False,
                timeout=20,
            )
        except Exception:
            _logger.exception('Could not read the contract PDF text')
            return None
        if result.returncode != 0 or not result.stdout:
            _logger.warning(
                'pdftotext could not read the contract PDF: %s',
                (result.stderr or b'')[:200],
            )
            return None
        try:
            root = ET.fromstring(result.stdout)
        except ET.ParseError:
            _logger.exception('Could not parse the contract PDF text')
            return None
        needle = (label or '').casefold()
        page_no = 0
        for element in root.iter():
            tag = element.tag.rsplit('}', 1)[-1]
            if tag == 'page':
                page_no += 1
                page_w = float(element.get('width') or 0)
                page_h = float(element.get('height') or 0)
                continue
            if tag != 'word' or page_no < 1 or needle not in (element.text or '').casefold():
                continue
            return {
                'page': page_no,
                'page_w': page_w,
                'page_h': page_h,
                'x0': float(element.get('xMin') or 0),
                'y0': float(element.get('yMin') or 0),
                'x1': float(element.get('xMax') or 0),
                'y1': float(element.get('yMax') or 0),
            }
        return None

    def _bo_hiring_create_or_get_contract_sign_request(self):
        """Create the Sign request after the applicant completed the form."""
        self.ensure_one()
        missing = self._bo_hiring_contract_missing_fields()
        if missing:
            raise UserError(_(
                'Complete the contract form first. Missing: %s'
            ) % ', '.join(missing))
        signer = self.bo_hiring_contract_signer_id
        if not signer or not signer.partner_id:
            raise UserError(_('Select the company user who will sign the contract.'))
        partner = self._bo_hiring_ensure_contract_partner()
        existing = self.bo_hiring_contract_sign_request_id
        if existing and existing.state not in ('canceled', 'signed'):
            return existing

        use_destiny = self.bo_hiring_contract_use_destiny or not self.bo_hiring_contract_template_id
        if use_destiny:
            template = self._bo_hiring_create_contract_sign_template_from_letter()
            self.sudo().write({'bo_hiring_contract_template_id': template.id})
        else:
            template = self.bo_hiring_contract_template_id
            if not template:
                raise UserError(_(
                    'Select a Sign template before sending the contract.'
                ))

        # Preserve item order: first role = applicant, following = employer.
        ordered_roles = []
        seen = set()
        for item in template.sign_item_ids.sorted(key=lambda rec: rec.id):
            role = item.responsible_id
            if role and role.id not in seen:
                seen.add(role.id)
                ordered_roles.append(role)
        if not ordered_roles:
            raise UserError(_(
                'The Sign template "%s" has no signer role.'
            ) % template.display_name)
        request_items = []
        for index, role in enumerate(ordered_roles):
            role_partner = partner if index == 0 else signer.partner_id
            request_items.append(Command.create({
                'partner_id': role_partner.id,
                'role_id': role.id,
            }))
        reference = _('Contract %s') % (
            self.bo_hiring_contract_full_name or self.partner_name or self.display_name
        )
        # Create as the company signer so Sign sender email is valid, and skip
        # automatic Sign mails (portal already redirects the applicant to Sign).
        SignRequest = self.env['sign.request'].sudo().with_context(no_sign_mail=True)
        if signer:
            SignRequest = SignRequest.with_user(signer).sudo()
        try:
            sign_request = SignRequest.create({
                'template_id': template.id,
                'reference': reference,
                'subject': reference,
                'message': False,
                'request_item_ids': request_items,
            })
        except (UserError, ValidationError):
            raise
        except Exception as exc:
            _logger.exception(
                'Sign request create failed for applicant %s', self.id,
            )
            raise UserError(_(
                'Could not create the Sign request: %s'
            ) % (str(exc) or exc.__class__.__name__)) from exc
        self.sudo().write({'bo_hiring_contract_sign_request_id': sign_request.id})
        self.sudo().message_post(
            body=_('Contract Sign request created: %s') % sign_request.display_name,
            subtype_xmlid='mail.mt_note',
        )
        return sign_request

    def _bo_hiring_contract_applicant_sign_url(self):
        self.ensure_one()
        sign_request = self.bo_hiring_contract_sign_request_id
        if not sign_request or sign_request.state in ('canceled', 'signed'):
            return False
        partner = self.partner_id
        # Prefer the applicant partner; fall back to any pending item. Do not
        # require state == 'sent' only — some Sign builds keep 'shared'.
        pending_states = ('sent', 'shared')
        items = sign_request.request_item_ids.filtered(
            lambda item: item.partner_id == partner
            and item.state in pending_states
        )
        item = items[:1] or sign_request.request_item_ids.filtered(
            lambda item: item.state in pending_states
        )[:1] or sign_request.request_item_ids.filtered(
            lambda item: item.state != 'completed'
        )[:1]
        if not item:
            return False
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        ).rstrip('/')
        return '%s/sign/document/%s/%s' % (
            base_url,
            sign_request.id,
            item.sudo().access_token,
        )

    def action_bo_hiring_create_employee_from_contract(self):
        """Manual retry: create employee/contract once the Sign request is signed."""
        check_hiring_user(self.env)
        for applicant in self:
            sign_request = applicant.bo_hiring_contract_sign_request_id
            if not sign_request:
                raise UserError(_(
                    'Applicant "%s" has no contract Sign request yet.'
                ) % applicant.display_name)
            if sign_request.state != 'signed':
                raise UserError(_(
                    'The contract Sign request must be fully signed before '
                    'creating the employee for "%s" (current state: %s).'
                ) % (applicant.display_name, sign_request.state))
            applicant._bo_hiring_create_employee_and_contract_from_sign()
        return True

    def _bo_hiring_contract_wage(self):
        """Full wage from backoffice terms, with salary_proposed as fallback."""
        self.ensure_one()
        wage = self.bo_hiring_wage or 0.0
        if not wage and 'salary_proposed' in self._fields:
            wage = self.salary_proposed or 0.0
        return wage

    def _bo_hiring_flex_wage_commands(self):
        """One2many commands to copy applicant flex lines onto hr.contract."""
        self.ensure_one()
        return [
            (0, 0, {
                'salary_rule_id': line.salary_rule_id.id or False,
                'fixed': line.fixed,
                'amount': line.amount,
                'percentage': line.percentage,
                'description': line.description or False,
            })
            for line in self.bo_hiring_flex_wage_ids
        ]

    def _bo_hiring_contract_terms_vals(self):
        """Values from the applicant Contract terms tab for hr.contract."""
        self.ensure_one()
        Contract = self.env['hr.contract']
        vals = {
            'wage': self._bo_hiring_contract_wage(),
        }
        if 'fix_wage_amount' in Contract._fields:
            vals['fix_wage_amount'] = self.bo_hiring_fix_wage_amount or 0.0
        if 'contract_type_id' in Contract._fields and self.bo_hiring_contract_type_id:
            vals['contract_type_id'] = self.bo_hiring_contract_type_id.id
        if 'flex_wage_ids' in Contract._fields and self.bo_hiring_flex_wage_ids:
            # Replace any previous detail so signed terms win.
            vals['flex_wage_ids'] = [(5, 0, 0)] + self._bo_hiring_flex_wage_commands()
        return vals

    def _bo_hiring_prepare_contract_create_vals(self, employee):
        """Base contract create values including Contract terms tab fields."""
        self.ensure_one()
        vals = {
            'name': _('Contract %s') % employee.name,
            'employee_id': employee.id,
            'job_id': self.job_id.id or False,
            'department_id': (
                self.department_id.id
                or employee.department_id.id
                or False
            ),
            'date_start': fields.Date.context_today(self),
            'company_id': employee.company_id.id,
        }
        vals.update(self._bo_hiring_contract_terms_vals())
        return vals

    def _bo_hiring_apply_contract_terms(self, contract):
        """Fill type, wage, fixed/flex salary from the applicant terms tab."""
        self.ensure_one()
        if not contract:
            return contract
        vals = self._bo_hiring_contract_terms_vals()
        if vals:
            contract.with_context(from_novelty=True).write(vals)
        return contract

    def _bo_hiring_create_employee_and_contract_from_sign(self):
        """Create employee + contract after the Sign request is fully signed."""
        self.ensure_one()
        if self.bo_hiring_contract_employee_created and self.emp_id:
            return self.emp_id
        missing = self._bo_hiring_contract_missing_fields()
        if missing:
            raise UserError(_(
                'Cannot create the employee; contract form incomplete: %s'
            ) % ', '.join(missing))

        partner = self._bo_hiring_ensure_contract_partner()
        bank = self._bo_hiring_ensure_contract_bank(partner)

        employee = self.emp_id
        if not employee:
            employee_vals = {
                'name': self.bo_hiring_contract_full_name,
                'job_id': self.job_id.id or False,
                'department_id': self.department_id.id or False,
                'company_id': (self.company_id or self.env.company).id,
                'work_email': self.bo_hiring_contract_email,
                'work_phone': self.bo_hiring_contract_phone,
                # Destiny Related Contact (hr_recruitment_extended.partner_id).
                'partner_id': partner.id,
            }
            if 'address_home_id' in self.env['hr.employee']._fields:
                employee_vals['address_home_id'] = partner.id
            if 'work_contact_id' in self.env['hr.employee']._fields:
                employee_vals['work_contact_id'] = partner.id
            employee = self.env['hr.employee'].sudo().create(employee_vals)
            self.sudo().write({'emp_id': employee.id})
            # Keep recruitment helper side-effects when available (stages, etc.).
            try:
                if hasattr(self, 'create_employee_from_applicant') and not self.emp_id:
                    self.sudo().create_employee_from_applicant()
            except Exception:
                _logger.exception(
                    'Optional create_employee_from_applicant side-effects failed '
                    'for applicant %s',
                    self.id,
                )
            employee = self.emp_id or employee

        # Identification / bank live on the partner in Destiny
        # (hr_recruitment_extended): identification_id and ident_type are related
        # readonly, bank_account_id is computed from partner.bank_ids. Writing
        # those on hr.employee raises and aborted employee creation after Sign.
        partner_sync = {}
        if self.bo_hiring_contract_identification:
            partner_sync['vat'] = self.bo_hiring_contract_identification
        if (
            'l10n_latam_identification_type_id' in partner._fields
            and self.bo_hiring_contract_identification_type_id
        ):
            partner_sync['l10n_latam_identification_type_id'] = (
                self.bo_hiring_contract_identification_type_id.id
            )
        if self.bo_hiring_worker_address:
            partner_sync['street'] = self.bo_hiring_worker_address
        if partner_sync:
            partner.sudo().write(partner_sync)

        emp_vals = {
            'name': self.bo_hiring_contract_full_name or employee.name,
            'work_email': self.bo_hiring_contract_email or employee.work_email,
            'work_phone': self.bo_hiring_contract_phone or employee.work_phone,
            'birthday': self.bo_hiring_contract_birthday,
            'country_id': self.bo_hiring_contract_nationality_id.id or False,
            'partner_id': partner.id,
        }
        if 'work_contact_id' in employee._fields:
            emp_vals['work_contact_id'] = partner.id
        if 'address_home_id' in employee._fields:
            emp_vals['address_home_id'] = partner.id
        if 'country_of_birth' in employee._fields:
            emp_vals['country_of_birth'] = self.bo_hiring_contract_country_of_birth_id.id
        if 'state_of_birth_id' in employee._fields:
            emp_vals['state_of_birth_id'] = self.bo_hiring_contract_state_of_birth_id.id
        if 'place_of_birth_id' in employee._fields:
            emp_vals['place_of_birth_id'] = self.bo_hiring_contract_city_of_birth_id.id
        if 'eps_id' in employee._fields:
            emp_vals['eps_id'] = self.bo_hiring_contract_eps_id.id
        if 'pension_fund_id' in employee._fields:
            emp_vals['pension_fund_id'] = self.bo_hiring_contract_pension_fund_id.id
        if 'arl_id' in employee._fields:
            emp_vals['arl_id'] = self.bo_hiring_contract_arl_id.id
        if 'found_layoffs_id' in employee._fields:
            emp_vals['found_layoffs_id'] = self.bo_hiring_contract_cesantias_id.id
        employee.sudo().write(emp_vals)
        # Refresh computed bank account from the partner banks just ensured.
        if bank and 'bank_account_id' in employee._fields:
            bank_field = employee._fields.get('bank_account_id')
            if bank_field and not bank_field.compute:
                employee.sudo().write({'bank_account_id': bank.id})
            elif hasattr(employee, '_compute_bank_account_id'):
                employee.invalidate_recordset(['bank_account_id'])
                employee._compute_bank_account_id()

        Contract = self.env['hr.contract'].sudo()
        contract = Contract.search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ('draft', 'open')),
        ], limit=1)
        if not contract:
            contract = Contract.with_context(from_novelty=True).create(
                self._bo_hiring_prepare_contract_create_vals(employee)
            )
        self._bo_hiring_apply_contract_terms(contract)

        self.sudo().write({'bo_hiring_contract_employee_created': True})
        self.message_post(
            body=_(
                'Employee %(employee)s and contract %(contract)s were created '
                'after the contract was fully signed.'
            ) % {
                'employee': employee.display_name,
                'contract': contract.display_name,
            },
            subtype_xmlid='mail.mt_note',
        )
        if self.job_id:
            self.job_id.sudo()._bo_hiring_close_after_contract_signed()
        return employee
