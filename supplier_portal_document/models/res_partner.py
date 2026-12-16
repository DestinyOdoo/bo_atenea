# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    supplier_document_ids = fields.One2many(
        'supplier.document.line',
        'partner_id',
        string='Supplier Documents',
    )
    documentation_status = fields.Selection(
        selection=[
            ('pending', 'Pending'),
            ('in_review', 'In Review'),
            ('validated', 'Validated'),
        ],
        string='Documentation Status',
        default='pending',
        tracking=True,
        copy=False,
    )
    supplier_document_count = fields.Integer(
        compute='_compute_supplier_document_count',
    )
    supplier_document_uploaded_count = fields.Integer(
        compute='_compute_supplier_document_count',
    )
    supplier_document_validated_count = fields.Integer(
        compute='_compute_supplier_document_count',
    )
    is_supplier_vendor = fields.Boolean(
        string='Supplier (Vendor)',
        compute='_compute_is_supplier_vendor',
        inverse='_inverse_is_supplier_vendor',
        help='Enable supplier documentation and portal upload for this contact.',
    )
    supplier_registration_date = fields.Datetime(
        string='Supplier Registration Date',
        readonly=True,
        copy=False,
    )

    @api.depends('supplier_rank')
    def _compute_is_supplier_vendor(self):
        for partner in self:
            partner.is_supplier_vendor = partner.supplier_rank > 0

    def _inverse_is_supplier_vendor(self):
        for partner in self:
            if partner.is_supplier_vendor and partner.supplier_rank == 0:
                partner.supplier_rank = 1
            elif not partner.is_supplier_vendor and partner.supplier_rank > 0:
                partner.supplier_rank = 0

    @api.depends('supplier_document_ids', 'supplier_document_ids.state')
    def _compute_supplier_document_count(self):
        for partner in self:
            lines = partner.supplier_document_ids
            partner.supplier_document_count = len(lines)
            partner.supplier_document_uploaded_count = len(lines.filtered(
                lambda line: line.state in ('uploaded', 'validated')
            ))
            partner.supplier_document_validated_count = len(lines.filtered(
                lambda line: line.state == 'validated'
            ))

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        partners._generate_supplier_document_lines()
        return partners

    def write(self, vals):
        res = super().write(vals)
        if 'supplier_rank' in vals and vals.get('supplier_rank', 0) > 0:
            self._generate_supplier_document_lines()
        return res

    def _ensure_supplier_portal_ready(self):
        """Enable supplier and document lines when a portal user opens upload."""
        for partner in self:
            if partner.supplier_rank <= 0:
                partner.supplier_rank = 1
            partner._generate_supplier_document_lines()

    def _generate_supplier_document_lines(self):
        DocumentLine = self.env['supplier.document.line']
        document_types = self.env['supplier.document.type'].search([
            ('active', '=', True),
        ])
        if not document_types:
            return
        for partner in self.filtered(lambda p: p.supplier_rank > 0):
            existing_type_ids = set(
                partner.supplier_document_ids.mapped('document_type_id').ids
            )
            for doc_type in document_types:
                if doc_type.id in existing_type_ids:
                    continue
                DocumentLine.create({
                    'partner_id': partner.id,
                    'document_type_id': doc_type.id,
                    'state': 'draft',
                })

    def action_validate_supplier_documentation(self):
        for partner in self:
            if not partner.supplier_document_ids:
                raise UserError(_(
                    'This supplier has no document lines configured.'
                ))
            pending_lines = partner.supplier_document_ids.filtered(
                lambda line: line.state != 'validated'
            )
            required_pending = pending_lines.filtered(
                lambda line: line.document_type_id.required
            )
            if required_pending:
                raise UserError(_(
                    'All required documents must be validated before approving '
                    'the supplier. Pending: %s'
                ) % ', '.join(required_pending.mapped('document_type_id.name')))
            partner.documentation_status = 'validated'
            partner.message_post(
                body=_('Supplier documentation has been fully validated.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_reset_documentation_to_pending(self):
        """Reopen validated supplier documentation for a new review cycle."""
        for partner in self:
            if partner.documentation_status != 'validated':
                raise UserError(_(
                    'Only suppliers with validated documentation can be '
                    'reset to Pending.'
                ))
            lines_to_reopen = partner.supplier_document_ids.filtered(
                lambda line: line.state == 'validated'
            )
            lines_to_reopen.write({'state': 'uploaded'})
            partner.write({'documentation_status': 'pending'})
            partner.message_post(
                body=_(
                    'Supplier documentation was reopened. Status changed from '
                    'Validated to Pending. The supplier can submit documents '
                    'for review again from the portal.'
                ),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def _get_missing_required_documents(self):
        self.ensure_one()
        required_lines = self.supplier_document_ids.filtered(
            lambda line: line.document_type_id.required
        )
        return required_lines.filtered(lambda line: not line.attachment_id)

    def _can_submit_documentation_for_review(self):
        """Show portal submit only while pending and docs are ready to send."""
        self.ensure_one()
        if self.documentation_status != 'pending':
            return False
        if self._get_missing_required_documents():
            return False
        return bool(self.supplier_document_ids.filtered(
            lambda line: line.attachment_id
            and line.state in ('draft', 'rejected', 'uploaded')
        ))

    def _send_submission_review_notification(self):
        template = self.env.ref(
            'supplier_portal_document.mail_template_supplier_submitted_for_review',
            raise_if_not_found=False,
        )
        if not template:
            return
        user_id = self.env['ir.config_parameter'].sudo().get_param(
            'supplier_portal_document.review_notify_user_id',
        )
        if not user_id:
            return
        user = self.env['res.users'].browse(int(user_id)).exists()
        if not user or not user.email:
            return
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        )
        for partner in self:
            partner_url = '%s/web#id=%s&model=res.partner&view_type=form' % (
                base_url.rstrip('/'), partner.id,
            )
            template.with_context(
                notify_user_name=user.name,
                notify_user_email=user.email,
                partner_review_url=partner_url,
            ).send_mail(
                partner.id,
                force_send=True,
                email_values={'email_to': user.email},
            )

    def action_submit_documentation_for_review(self):
        """Called from portal: all required documents must have attachments."""
        for partner in self:
            missing = partner._get_missing_required_documents()
            if missing:
                raise UserError(_(
                    'The following required documents are missing: %s'
                ) % ', '.join(missing.mapped('document_type_id.name')))
            if not partner._can_submit_documentation_for_review():
                raise UserError(_(
                    'Documentation cannot be submitted. It may already be under '
                    'review or there are no new documents to send.'
                ))
            lines_to_submit = partner.supplier_document_ids.filtered(
                lambda line: line.attachment_id
                and line.state in ('draft', 'rejected', 'uploaded')
            )
            lines_to_submit.write({'state': 'uploaded'})
            partner.documentation_status = 'in_review'
            partner.message_post(
                body=_('Supplier submitted documentation for review via portal.'),
                subtype_xmlid='mail.mt_note',
            )
            partner._send_submission_review_notification()
        return True

    def action_open_supplier_documents(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Supplier Documents'),
            'res_model': 'supplier.document.line',
            'view_mode': 'tree,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    @api.model
    def _supplier_registration_field_map(self):
        return {
            'name': _('Name'),
            'street': _('Address'),
            'city_id': _('City'),
            'country_id': _('Country'),
            'state_id': _('State'),
            'phone': _('Phone'),
            'mobile': _('Mobile'),
            'email': _('Email'),
            'l10n_latam_identification_type_id': _('Identification Type'),
            'vat': _('Identification Number'),
            'type_regime_id': _('Regime Type'),
            'type_liability_id': _('Liability Type'),
            'bank_id': _('Bank'),
            'acc_number': _('Account Number'),
            'acc_type': _('Account Type'),
        }

    @api.model
    def _validate_supplier_registration_values(self, values):
        required_keys = [
            'name', 'street', 'city_id', 'country_id', 'state_id',
            'phone', 'email', 'l10n_latam_identification_type_id', 'vat',
            'type_regime_id', 'type_liability_id', 'bank_id',
            'acc_number', 'acc_type',
        ]
        labels = self._supplier_registration_field_map()
        missing = [
            labels[key] for key in required_keys
            if not values.get(key)
        ]
        if missing:
            raise UserError(_(
                'Please complete the required fields: %s'
            ) % ', '.join(missing))
        if '@' not in values.get('email', ''):
            raise UserError(_('Please enter a valid email address.'))

    @api.model
    def _check_supplier_registration_duplicates(self, email, vat):
        Partner = self.sudo()
        if Partner.search([('email', '=ilike', email)], limit=1):
            raise UserError(_(
                'A contact with this email is already registered.'
            ))
        if vat and Partner.search([('vat', '=', vat)], limit=1):
            raise UserError(_(
                'A contact with this identification number is already registered.'
            ))

    @api.model
    def create_from_supplier_registration(self, values):
        self._validate_supplier_registration_values(values)
        self._check_supplier_registration_duplicates(
            values['email'].strip(),
            values.get('vat', '').strip(),
        )

        city = self.env['res.city'].sudo().browse(int(values['city_id']))
        if not city.exists():
            raise UserError(_('Please select a valid city.'))
        state = self.env['res.country.state'].sudo().browse(
            int(values['state_id']),
        )
        if not state.exists():
            raise UserError(_('Please select a valid state.'))
        country_id = int(values['country_id'])
        if state.country_id.id != country_id:
            raise UserError(_(
                'The selected state does not belong to the selected country.'
            ))
        if city.state_id and city.state_id != state:
            raise UserError(_(
                'The selected city does not belong to the selected state.'
            ))
        if city.country_id and city.country_id.id != country_id:
            raise UserError(_(
                'The selected city does not belong to the selected country.'
            ))

        email = values['email'].strip()
        partner_vals = {
            'name': values['name'].strip(),
            'street': values['street'].strip(),
            'city_id': city.id,
            'country_id': country_id,
            'state_id': state.id,
            'phone': values['phone'].strip(),
            'mobile': (values.get('mobile') or '').strip() or False,
            'email': email,
            'l10n_latam_identification_type_id': int(
                values['l10n_latam_identification_type_id']
            ),
            'vat': values['vat'].strip(),
            'type_regime_id': int(values['type_regime_id']),
            'type_liability_id': int(values['type_liability_id']),
            'tax_resident_co': bool(values.get('tax_resident_co')),
            'supplier_rank': 1,
            'supplier_registration_date': fields.Datetime.now(),
            'documentation_status': 'pending',
        }
        if 'email_edi' in self._fields:
            partner_vals['email_edi'] = email
        if 'document_type_id' in self._fields:
            partner_vals['document_type_id'] = partner_vals[
                'l10n_latam_identification_type_id'
            ]

        partner = self.sudo().create(partner_vals)
        partner._generate_supplier_document_lines()

        bank_vals = {
            'partner_id': partner.id,
            'bank_id': int(values['bank_id']),
            'acc_number': values['acc_number'].strip(),
            'acc_holder_name': partner.name,
        }
        PartnerBank = self.env['res.partner.bank']
        if 'type' in PartnerBank._fields:
            bank_vals['type'] = values['acc_type']
        PartnerBank.sudo().create(bank_vals)

        try:
            partner._send_supplier_portal_invitation()
        except Exception:
            _logger.exception(
                'Supplier portal invitation failed for partner %s',
                partner.id,
            )
        partner.message_post(
            body=_('Supplier registered through the public website form.'),
            subtype_xmlid='mail.mt_note',
        )
        return partner

    def _send_supplier_portal_invitation(self):
        template = self.env.ref(
            'supplier_portal_document.mail_template_supplier_registration_portal',
            raise_if_not_found=False,
        )
        for partner in self:
            if not partner.email:
                continue
            if not partner._grant_portal_access():
                continue
            if template:
                portal_url = partner._get_supplier_portal_signup_url()
                partner.with_context(
                    portal_signup_url=portal_url,
                ).message_post_with_source(
                    template,
                    email_layout_xmlid='mail.mail_notification_light',
                    subtype_xmlid='mail.mt_comment',
                )

    def _grant_portal_access(self):
        self.ensure_one()
        partner = self.sudo()
        Users = self.env['res.users'].sudo()
        portal_group = self.env.ref('base.group_portal')
        user = Users.search([('partner_id', '=', partner.id)], limit=1)
        if not user:
            user = Users.search([('login', '=ilike', partner.email)], limit=1)
        if not user:
            user = Users.create({
                'name': partner.name,
                'login': partner.email,
                'email': partner.email,
                'partner_id': partner.id,
                'groups_id': [(6, 0, [portal_group.id])],
            })
        elif not user.has_group('base.group_portal'):
            user.write({'groups_id': [(4, portal_group.id)]})
        if user.partner_id != partner:
            user.write({'partner_id': partner.id})
        return True

    def _get_supplier_portal_signup_url(self):
        self.ensure_one()
        partner = self.sudo()
        signup_type = 'reset' if partner.user_ids else 'signup'
        partner.signup_prepare(signup_type=signup_type)

        signup_url = ''
        if hasattr(partner, '_get_signup_url_for_action'):
            signup_url = partner._get_signup_url_for_action().get(partner.id, '')
        elif 'signup_url' in partner._fields:
            partner.invalidate_recordset(['signup_url'])
            signup_url = partner.signup_url or ''

        if not signup_url and partner.signup_token:
            from werkzeug.urls import url_encode
            base_url = self.env['ir.config_parameter'].sudo().get_param(
                'web.base.url', '',
            ).rstrip('/')
            route = 'reset_password' if signup_type == 'reset' else signup_type
            query = {
                'db': self.env.cr.dbname,
                'token': partner.signup_token,
            }
            if signup_type != 'reset':
                query['signup_email'] = partner.email
            signup_url = '%s/web/%s?%s' % (base_url, route, url_encode(query))
        elif signup_url and not signup_url.startswith('http'):
            base_url = self.env['ir.config_parameter'].sudo().get_param(
                'web.base.url', '',
            ).rstrip('/')
            signup_url = '%s%s' % (base_url, signup_url)
        return signup_url
