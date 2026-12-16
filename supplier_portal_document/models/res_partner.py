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
    supplier_registration_website_id = fields.Many2one(
        'website',
        string='Registration Website',
        readonly=True,
        copy=False,
        help='Website from which the supplier registered. Used for portal '
             'invitation and login links in multi-company / multi-website setups.',
    )
    is_supplier_portal_registration = fields.Boolean(
        string='Registrado desde portal de proveedores',
        default=False,
        copy=False,
        tracking=True,
        help='Marque si el contacto se registró (o debe tratarse) como proveedor '
             'desde el formulario público. Solo estos contactos reciben envíos '
             'automáticos de firma electrónica.',
    )
    payment_platform_ids = fields.One2many(
        'res.partner.payment.platform',
        'partner_id',
        string='Payment Platforms',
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

    @api.depends(
        'supplier_document_ids',
        'supplier_document_ids.state',
        'company_id',
        'supplier_registration_website_id',
    )
    def _compute_supplier_document_count(self):
        for partner in self:
            lines = partner._get_applicable_document_lines()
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
        if self.env.context.get('skip_supplier_document_regen'):
            return res
        if {
            'supplier_rank',
            'company_id',
            'supplier_registration_website_id',
        }.intersection(vals):
            self.filtered(lambda p: p.supplier_rank > 0)._generate_supplier_document_lines()
        return res

    def _ensure_supplier_portal_ready(self):
        """Prepare portal-registered suppliers when they open the documents page.

        Employees (or other portal users) without
        ``is_supplier_portal_registration`` must not be turned into suppliers
        nor receive signature emails.
        """
        for partner in self:
            partner._ensure_portal_company_consistency()
            partner._sync_supplier_company_from_website()
            if not partner.is_supplier_portal_registration:
                continue
            if partner.supplier_rank <= 0:
                partner.with_context(skip_supplier_document_regen=True).write({
                    'supplier_rank': 1,
                })
            partner._generate_supplier_document_lines()

    def _ensure_portal_company_consistency(self):
        """Keep portal suppliers usable in multicompany.

        Document types are scoped by registration website company, not by
        forcing partner.company_id. Setting partner.company_id to a website
        company that the portal user cannot access raises:
        "The selected company is not compatible with the companies of the
        related users".
        """
        Users = self.env['res.users'].sudo()
        for partner in self:
            if not partner.company_id:
                continue
            users = partner.user_ids or Users.search(
                [('partner_id', '=', partner.id)], limit=1,
            )
            if not users:
                continue
            user = users[0]
            if partner.company_id in user.company_ids:
                continue
            # Shared contact: clear incompatible company; docs still use website
            partner.with_context(skip_supplier_document_regen=True).write({
                'company_id': False,
            })

    def _sync_supplier_company_from_website(self, website=None):
        """Store registration website from current domain (do not set company_id).

        partner.company_id is intentionally left empty for portal suppliers so
        the contact stays shared across companies. Applicable documents are
        resolved via supplier_registration_website_id.company_id.
        """
        for partner in self:
            site = website or partner.supplier_registration_website_id
            if not site:
                website_id = self.env.context.get('website_id')
                if website_id:
                    site = self.env['website'].sudo().browse(website_id)
                    if not site.exists():
                        site = False
            if site and not partner.supplier_registration_website_id:
                partner.with_context(skip_supplier_document_regen=True).write({
                    'supplier_registration_website_id': site.id,
                })

    def _resolve_supplier_document_company(self):
        """Company used to decide which document types apply.

        Priority: registration website company → partner.company_id →
        current website (domain) from context.
        """
        self.ensure_one()
        website = self.supplier_registration_website_id
        if website and website.company_id:
            return website.company_id
        if self.company_id:
            return self.company_id
        website_id = self.env.context.get('website_id')
        if website_id:
            website = self.env['website'].sudo().browse(website_id)
            if website.exists() and website.company_id:
                return website.company_id
        return self.env['res.company']

    def _get_applicable_document_types(self):
        """Document types required for this supplier's company (multicompany)."""
        self.ensure_one()
        company = self._resolve_supplier_document_company()
        return self.env['supplier.document.type'].search_for_company(company)

    def _get_applicable_document_lines(self):
        self.ensure_one()
        applicable_types = self._get_applicable_document_types()
        return self.supplier_document_ids.filtered(
            lambda line: line.document_type_id in applicable_types
        )

    def _prune_non_applicable_document_lines(self):
        """Remove empty draft lines that no longer apply to the supplier company."""
        for partner in self:
            applicable_types = partner._get_applicable_document_types()
            obsolete = partner.supplier_document_ids.filtered(
                lambda line: line.document_type_id not in applicable_types
                and line.state == 'draft'
                and not line.attachment_id
                and not line.sign_request_id
            )
            if obsolete:
                obsolete.unlink()

    def _generate_supplier_document_lines(self):
        DocumentLine = self.env['supplier.document.line']
        for partner in self.filtered(lambda p: p.supplier_rank > 0):
            partner._prune_non_applicable_document_lines()
            document_types = partner._get_applicable_document_types()
            if not document_types:
                continue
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
            partner._send_supplier_sign_requests()

    def _send_supplier_sign_requests(self):
        """Send Sign requests only for suppliers registered via the portal."""
        if self.env.context.get('skip_supplier_sign_send'):
            return
        partners = self.filtered(
            lambda partner: partner.is_supplier_portal_registration
        ).with_context(skip_supplier_sign_send=True)
        for partner in partners:
            if not partner.email:
                continue
            # Refresh from DB so we never recreate requests already linked.
            partner.invalidate_recordset(['supplier_document_ids'])
            pending_sign_lines = partner._get_applicable_document_lines().filtered(
                lambda line: line.requires_signature
                and line.document_type_id.sign_template_id
                and not line.sign_request_id
                and not line.is_signed
            )
            for line in pending_sign_lines:
                try:
                    line._create_sign_request()
                except Exception:
                    _logger.exception(
                        'Failed to create Sign request for supplier %s, document %s',
                        partner.id,
                        line.document_type_id.display_name,
                    )
                    partner.message_post(
                        body=_(
                            'Could not send signature request for document '
                            '"%(document)s". Check the Sign template and try again.',
                            document=line.document_type_id.name,
                        ),
                        subtype_xmlid='mail.mt_note',
                    )

    def action_resend_supplier_sign_requests(self):
        """Resend signature requests from the partner Documentation tab."""
        resent = 0
        for partner in self:
            if not partner.is_supplier_portal_registration:
                raise UserError(_(
                    'Solo se pueden reenviar firmas a contactos marcados como '
                    '"Registrado desde portal de proveedores".'
                ))
            if not partner.email:
                raise UserError(_(
                    'El contacto "%s" no tiene correo electrónico.'
                ) % partner.display_name)
            if partner.supplier_rank <= 0:
                partner.with_context(skip_supplier_document_regen=True).write({
                    'supplier_rank': 1,
                })
            partner.with_context(skip_supplier_sign_send=True)._generate_supplier_document_lines()
            pending_lines = partner._get_applicable_document_lines().filtered(
                lambda line: line.requires_signature
                and line.document_type_id.sign_template_id
                and not line.is_signed
            )
            if not pending_lines:
                raise UserError(_(
                    'No hay documentos pendientes de firma para %s.'
                ) % partner.display_name)
            for line in pending_lines:
                if line.sign_request_id and line.sign_request_id.state not in (
                    'signed', 'canceled', 'expired',
                ):
                    try:
                        line.sign_request_id.sudo().cancel()
                    except UserError:
                        pass
                    line.sudo().write({'sign_request_id': False})
                elif line.sign_request_id and line.sign_request_id.state in (
                    'canceled', 'expired',
                ):
                    line.sudo().write({'sign_request_id': False})
                line._create_sign_request()
                resent += 1
            partner.message_post(
                body=_(
                    'Se reenviaron %(count)s solicitud(es) de firma electrónica '
                    'desde el back-office.'
                ) % {'count': resent},
                subtype_xmlid='mail.mt_note',
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Firmas reenviadas'),
                'message': _(
                    'Se reenviaron %s solicitud(es) de firma.'
                ) % resent,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_validate_supplier_documentation(self):
        for partner in self:
            lines = partner._get_applicable_document_lines()
            if not lines:
                raise UserError(_(
                    'This supplier has no document lines configured.'
                ))
            pending_lines = lines.filtered(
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
            lines_to_reopen = partner._get_applicable_document_lines().filtered(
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

    def _ensure_signed_document_attachments(self):
        """Backfill signed PDFs on lines that are signed but missing attachment."""
        for partner in self:
            for line in partner._get_applicable_document_lines().filtered(
                lambda item: item.requires_signature
                and item.sign_request_id
                and item.sign_request_id.state == 'signed'
                and not item.attachment_id
            ):
                line._attach_signed_document(line.sign_request_id)

    def _is_document_line_ready(self, line):
        """A line is ready when signed (if required) or has an attachment."""
        if line.requires_signature:
            return bool(line.is_signed and line.attachment_id)
        return bool(line.attachment_id)

    def _get_missing_required_documents(self):
        self.ensure_one()
        self._ensure_signed_document_attachments()
        required_lines = self._get_applicable_document_lines().filtered(
            lambda line: line.document_type_id.required
        )
        return required_lines.filtered(
            lambda line: not self._is_document_line_ready(line)
        )

    def _can_submit_documentation_for_review(self):
        """Show portal submit only while pending, uploads done and signatures done."""
        self.ensure_one()
        if self.documentation_status != 'pending':
            return False
        self._ensure_signed_document_attachments()
        if self._get_missing_required_documents():
            return False
        return bool(self._get_applicable_document_lines().filtered(
            lambda line: self._is_document_line_ready(line)
            and line.state in ('draft', 'rejected', 'uploaded')
        ))

    def _get_review_notify_users(self):
        """Users configured to receive documentation review notifications."""
        user_ids = self.env['res.config.settings']._get_review_notify_user_ids_from_params()
        if not user_ids:
            return self.env['res.users']
        return self.env['res.users'].browse(user_ids).exists().filtered(
            lambda user: not user.share and user.email
        )

    def _send_submission_review_notification(self):
        template = self.env.ref(
            'supplier_portal_document.mail_template_supplier_submitted_for_review',
            raise_if_not_found=False,
        )
        if not template:
            return
        users = self._get_review_notify_users()
        if not users:
            return
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        )
        for partner in self:
            partner_url = '%s/web#id=%s&model=res.partner&view_type=form' % (
                base_url.rstrip('/'), partner.id,
            )
            notified_names = []
            for user in users:
                partner.with_context(
                    notify_user_name=user.name,
                    notify_user_email=user.email,
                    partner_review_url=partner_url,
                ).message_post_with_source(
                    template,
                    email_layout_xmlid='mail.mail_notification_light',
                    subtype_xmlid='mail.mt_comment',
                )
                notified_names.append(user.name)
            if notified_names:
                partner.message_post(
                    body=_(
                        'Documentation review notification sent to: %s'
                    ) % ', '.join(notified_names),
                    subtype_xmlid='mail.mt_note',
                )

    def action_submit_documentation_for_review(self):
        """Called from portal: required uploads and signatures must be complete."""
        for partner in self:
            missing = partner._get_missing_required_documents()
            if missing:
                raise UserError(_(
                    'The following required documents are missing or not signed: %s'
                ) % ', '.join(missing.mapped('document_type_id.name')))
            unsigned = partner._get_applicable_document_lines().filtered(
                lambda line: line.requires_signature
                and line.document_type_id.required
                and not line.is_signed
            )
            if unsigned:
                raise UserError(_(
                    'Please sign the following documents before submitting: %s'
                ) % ', '.join(unsigned.mapped('document_type_id.name')))
            if not partner._can_submit_documentation_for_review():
                raise UserError(_(
                    'Documentation cannot be submitted. It may already be under '
                    'review or there are no new documents to send.'
                ))
            lines_to_submit = partner._get_applicable_document_lines().filtered(
                lambda line: partner._is_document_line_ready(line)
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
            'domain': [
                ('partner_id', '=', self.id),
                ('document_type_id', 'in', self._get_applicable_document_types().ids),
            ],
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
            'payment_method': _('Payment Method'),
            'bank_id': _('Bank'),
            'acc_number': _('Account Number'),
            'acc_type': _('Account Type'),
            'payment_platform_id': _('Payment Platform'),
            'payment_reference': _('Payment Reference'),
        }

    @api.model
    def _is_foreign_nit_identification(self, identification_type_id):
        if not identification_type_id:
            return False
        id_type = self.env['l10n_latam.identification.type'].sudo().browse(
            int(identification_type_id),
        )
        return bool(
            id_type.exists()
            and id_type.l10n_co_document_code == 'external_id'
        )

    @api.model
    def _validate_supplier_registration_values(self, values):
        required_keys = [
            'name', 'street', 'city_id', 'country_id', 'state_id',
            'phone', 'email', 'l10n_latam_identification_type_id', 'vat',
            'payment_method',
        ]
        if not self._is_foreign_nit_identification(
            values.get('l10n_latam_identification_type_id'),
        ):
            required_keys.extend(['type_regime_id', 'type_liability_id'])

        payment_method = values.get('payment_method')
        if payment_method == 'colombia_bank':
            required_keys.extend(['bank_id', 'acc_number', 'acc_type'])
        elif payment_method == 'payment_platform':
            required_keys.extend(['payment_platform_id', 'payment_reference'])
        elif payment_method:
            raise UserError(_('Please select a valid payment method.'))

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
            'tax_resident_co': bool(values.get('tax_resident_co')),
            'supplier_rank': 1,
            'supplier_registration_date': fields.Datetime.now(),
            'documentation_status': 'pending',
            'is_supplier_portal_registration': True,
        }

        website = self._get_website_from_registration_values(values)
        if website:
            partner_vals['supplier_registration_website_id'] = website.id
            # Do NOT set partner.company_id from the website: portal users often
            # cannot access that company and Odoo raises a multicompany error.
            # Document requirements are filtered via the registration website.

        if values.get('type_regime_id'):
            partner_vals['type_regime_id'] = int(values['type_regime_id'])
        if values.get('type_liability_id'):
            partner_vals['type_liability_id'] = int(values['type_liability_id'])
        if 'email_edi' in self._fields:
            partner_vals['email_edi'] = email
        if 'document_type_id' in self._fields:
            partner_vals['document_type_id'] = partner_vals[
                'l10n_latam_identification_type_id'
            ]

        # create() already runs _generate_supplier_document_lines() (and Sign
        # requests). Do not call those again or Sign documents are duplicated.
        partner = self.sudo().create(partner_vals)

        payment_method = values.get('payment_method')
        if payment_method == 'colombia_bank':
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
        elif payment_method == 'payment_platform':
            self.env['res.partner.payment.platform'].sudo().create({
                'partner_id': partner.id,
                'platform_id': int(values['payment_platform_id']),
                'payment_reference': values['payment_reference'].strip(),
                'additional_data': (
                    (values.get('additional_data') or '').strip() or False
                ),
            })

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

    @api.model
    def _get_website_from_registration_values(self, values):
        """Resolve website used during public supplier registration."""
        website_id = values.get('website_id') or self.env.context.get('website_id')
        if website_id:
            website = self.env['website'].sudo().browse(int(website_id))
            if website.exists():
                return website
        return self.env['website']

    def _get_supplier_portal_base_url(self):
        """Base URL of the website/company where the supplier registered."""
        self.ensure_one()
        partner = self.sudo()
        website = partner.supplier_registration_website_id
        if website:
            base = (website.domain or website.get_base_url() or '').rstrip('/')
            if base:
                return base
        if partner.company_id and partner.company_id.website_id:
            company_website = partner.company_id.website_id
            base = (
                company_website.domain
                or company_website.get_base_url()
                or ''
            ).rstrip('/')
            if base:
                return base
        return partner.get_base_url().rstrip('/')

    def _rewrite_url_with_base(self, url, base_url):
        """Keep path/query from url but force the given website base."""
        if not url or not base_url:
            return url
        from urllib.parse import urljoin, urlparse, urlunparse

        parsed = urlparse(url)
        base = base_url if '://' in base_url else 'https://%s' % base_url
        base_parsed = urlparse(base)
        if not base_parsed.netloc and base_parsed.path:
            # domain stored without scheme, e.g. "empresa.example.com"
            base = 'https://%s' % base_url.lstrip('/')
            base_parsed = urlparse(base)
        path = parsed.path or '/'
        query = parsed.query
        rewritten = urlunparse((
            base_parsed.scheme or 'https',
            base_parsed.netloc,
            path,
            '',
            query,
            '',
        ))
        # If original was relative, urljoin is safer
        if not parsed.scheme and not parsed.netloc:
            return urljoin(base.rstrip('/') + '/', url.lstrip('/'))
        return rewritten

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
        # Prefer website company for the user session, without forcing it on partner
        website_company = (
            partner.supplier_registration_website_id.company_id
            if partner.supplier_registration_website_id else self.env['res.company']
        )
        user_company = website_company or partner.company_id
        if not user:
            user_vals = {
                'name': partner.name,
                'login': partner.email,
                'email': partner.email,
                'partner_id': partner.id,
                'groups_id': [(6, 0, [portal_group.id])],
            }
            if user_company:
                user_vals['company_id'] = user_company.id
                user_vals['company_ids'] = [(6, 0, user_company.ids)]
            user = Users.create(user_vals)
        elif not user.has_group('base.group_portal'):
            user.write({'groups_id': [(4, portal_group.id)]})
        if user.partner_id != partner:
            user.write({'partner_id': partner.id})
        if user_company and user_company not in user.company_ids:
            user.write({
                'company_ids': [(4, user_company.id)],
                'company_id': user_company.id,
            })
        # If partner.company_id conflicts with portal user companies, clear it
        partner._ensure_portal_company_consistency()
        return True

    def _get_supplier_portal_signup_url(self):
        """Signup/reset URL forced to the registration website domain."""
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

        base_url = partner._get_supplier_portal_base_url()

        if not signup_url and partner.signup_token:
            from werkzeug.urls import url_encode
            route = 'reset_password' if signup_type == 'reset' else signup_type
            query = {
                'db': self.env.cr.dbname,
                'token': partner.signup_token,
            }
            if signup_type != 'reset':
                query['signup_email'] = partner.email
            signup_url = '%s/web/%s?%s' % (
                base_url.rstrip('/'), route, url_encode(query),
            )
        elif signup_url:
            signup_url = partner._rewrite_url_with_base(signup_url, base_url)

        # After setting the password, land on supplier documents portal.
        if signup_url and 'redirect=' not in signup_url:
            from werkzeug.urls import url_encode
            separator = '&' if '?' in signup_url else '?'
            signup_url = '%s%s%s' % (
                signup_url,
                separator,
                url_encode({'redirect': '/my/supplier/documents'}),
            )
        return signup_url
