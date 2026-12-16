# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class SupplierDocumentLine(models.Model):
    _name = 'supplier.document.line'
    _description = 'Supplier Document Line'
    _order = 'document_type_id, id'

    partner_id = fields.Many2one(
        'res.partner',
        string='Supplier',
        required=True,
        ondelete='cascade',
        index=True,
    )
    document_type_id = fields.Many2one(
        'supplier.document.type',
        string='Document Type',
        required=True,
        ondelete='restrict',
    )
    attachment_id = fields.Many2one(
        'ir.attachment',
        string='Attachment',
        ondelete='set null',
        copy=False,
    )
    attachment_name = fields.Char(
        related='attachment_id.name',
        string='File Name',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Pending Upload'),
            ('uploaded', 'Uploaded'),
            ('validated', 'Validated'),
            ('rejected', 'Rejected'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    rejection_reason = fields.Text(
        string='Rejection Reason',
    )
    required = fields.Boolean(
        related='document_type_id.required',
        store=True,
    )
    document_company_id = fields.Many2one(
        related='document_type_id.company_id',
        string='Document Company',
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        related='partner_id.company_id',
        store=True,
        index=True,
    )
    requires_signature = fields.Boolean(
        related='document_type_id.requires_signature',
        store=True,
    )
    sign_template_id = fields.Many2one(
        related='document_type_id.sign_template_id',
    )
    sign_request_id = fields.Many2one(
        'sign.request',
        string='Signature Request',
        copy=False,
        ondelete='set null',
    )
    sign_state = fields.Selection(
        related='sign_request_id.state',
        string='Signature Status',
    )
    has_sign_request = fields.Boolean(
        string='Has Signature Request',
        compute='_compute_is_signed',
        store=True,
    )
    is_signed = fields.Boolean(
        string='Signed',
        compute='_compute_is_signed',
        store=True,
    )

    _sql_constraints = [
        (
            'partner_document_type_unique',
            'unique(partner_id, document_type_id)',
            'Each document type can only be assigned once per supplier.',
        ),
    ]

    @api.depends('sign_request_id', 'sign_request_id.state')
    def _compute_is_signed(self):
        for record in self:
            record.has_sign_request = bool(record.sign_request_id)
            record.is_signed = bool(
                record.sign_request_id
                and record.sign_request_id.state == 'signed'
            )

    @api.constrains('attachment_id', 'state')
    def _check_attachment_on_uploaded(self):
        for record in self:
            if record.state in ('uploaded', 'validated') and not record.attachment_id:
                raise UserError(_(
                    'An attachment is required when the document is uploaded or validated.'
                ))

    def action_mark_uploaded(self):
        for record in self:
            if not record.attachment_id:
                raise UserError(_('Please upload a file before marking as uploaded.'))
            record.state = 'uploaded'

    def action_validate(self):
        for record in self:
            if not record.attachment_id:
                raise UserError(_('Cannot validate a document without an attachment.'))
            if record.requires_signature and not record.is_signed:
                raise UserError(_(
                    'Cannot validate "%(document)s" until it has been signed.',
                    document=record.document_type_id.name,
                ))
            record.write({
                'state': 'validated',
                'rejection_reason': False,
            })

    def action_reject(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reject Document'),
            'res_model': 'supplier.document.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_document_line_id': self.id,
            },
        }

    def action_reject_with_reason(self, reason):
        """Reject document, notify supplier and set partner back to pending."""
        for record in self:
            if record.attachment_id:
                record.attachment_id.sudo().unlink()
            if record.sign_request_id and record.sign_request_id.state not in (
                'signed', 'canceled',
            ):
                try:
                    record.sign_request_id.sudo().cancel()
                except UserError:
                    pass
            record.write({
                'state': 'rejected',
                'rejection_reason': reason,
                'attachment_id': False,
                'sign_request_id': False,
            })
            partner = record.partner_id
            if partner.documentation_status != 'pending':
                partner.write({'documentation_status': 'pending'})
                partner.message_post(
                    body=_(
                        'Documentation status set to Pending after rejecting '
                        'document "%(document)s". The supplier must upload '
                        'the document again.',
                        document=record.document_type_id.name,
                    ),
                    subtype_xmlid='mail.mt_note',
                )
            record._send_rejection_email()
            if record.requires_signature:
                partner._send_supplier_sign_requests()

    def _send_rejection_email(self):
        template = self.env.ref(
            'supplier_portal_document.mail_template_supplier_document_rejected',
            raise_if_not_found=False,
        )
        for record in self:
            partner = record.partner_id.sudo()
            if not partner.email:
                partner.message_post(
                    body=_(
                        'Rejection notification could not be sent: '
                        'supplier has no email address.'
                    ),
                    subtype_xmlid='mail.mt_note',
                )
                continue
            if template:
                partner.with_context(
                    document_name=record.document_type_id.name,
                    rejection_reason=record.rejection_reason,
                ).message_post_with_source(
                    template,
                    email_layout_xmlid='mail.mail_notification_light',
                    subtype_xmlid='mail.mt_comment',
                )

    def action_reset_draft(self):
        for record in self:
            record.write({
                'state': 'draft',
                'rejection_reason': False,
            })

    def action_send_sign_request(self):
        """Manual resend of signature request from back office."""
        for record in self:
            if not record.requires_signature:
                raise UserError(_(
                    'Document type "%(document)s" has no Sign template configured.',
                    document=record.document_type_id.name,
                ))
            if record.is_signed:
                raise UserError(_(
                    'Document "%(document)s" is already signed.',
                    document=record.document_type_id.name,
                ))
            if record.sign_request_id and record.sign_request_id.state not in (
                'canceled', 'expired',
            ):
                raise UserError(_(
                    'A signature request already exists for "%(document)s".',
                    document=record.document_type_id.name,
                ))
            record.sign_request_id = False
            record._create_sign_request()
        return True

    def _create_sign_request(self):
        """Create and send a Sign request using the configured template."""
        self.ensure_one()
        template = self.document_type_id.sign_template_id
        if not template:
            return self.env['sign.request']
        if not self.partner_id.email:
            raise UserError(_(
                'Supplier "%(partner)s" has no email; cannot send signature request.',
                partner=self.partner_id.display_name,
            ))

        # Re-read: avoid duplicates when create()/registration call this twice
        # or when Sign create re-enters partner hooks before linking.
        self.invalidate_recordset(['sign_request_id', 'is_signed'])
        if self.sign_request_id and self.sign_request_id.state not in (
            'canceled', 'expired',
        ):
            return self.sign_request_id

        roles = template.sign_item_ids.mapped('responsible_id')
        role_ids = []
        for role in roles:
            if role.id not in role_ids:
                role_ids.append(role.id)
        if not role_ids:
            role_ids = [self.env.ref('sign.sign_item_role_default').id]

        reference = _('%(doc)s - %(partner)s') % {
            'doc': self.document_type_id.name,
            'partner': self.partner_id.name,
        }
        # Reuse an open request already created for this line/partner+template
        # (orphans from a previous duplicate run).
        existing = self.env['sign.request'].sudo().search([
            ('template_id', '=', template.id),
            ('reference', '=', reference),
            ('state', 'not in', ('signed', 'canceled', 'expired')),
            ('request_item_ids.partner_id', '=', self.partner_id.id),
        ], limit=1, order='id desc')
        if existing:
            self.sudo().write({'sign_request_id': existing.id})
            return existing

        sign_request = self.env['sign.request'].sudo().with_context(
            skip_supplier_sign_send=True,
        ).create({
            'template_id': template.id,
            'reference': reference,
            'subject': _('Please sign: %s') % self.document_type_id.name,
            'message': _(
                '<p>Dear %(name)s,</p>'
                '<p>Please sign the document <strong>%(doc)s</strong> '
                'as part of your supplier registration.</p>'
            ) % {
                'name': self.partner_id.name,
                'doc': self.document_type_id.name,
            },
            'request_item_ids': [
                Command.create({
                    'partner_id': self.partner_id.id,
                    'role_id': role_id,
                })
                for role_id in role_ids
            ],
        })
        self.sudo().write({'sign_request_id': sign_request.id})
        return sign_request

    def get_portal_sign_url(self):
        """Public sign URL for the supplier portal.

        Use /sign/document (not /sign/document/mail): the mail route requires
        timestamp/exp query params from the email link and returns 404 without them.
        Prefer the next pending item for this partner when the request is multi-role.
        """
        self.ensure_one()
        sign_request = self.sudo().sign_request_id
        if not sign_request or sign_request.state in ('canceled', 'expired'):
            return False
        if sign_request.state == 'signed':
            return False
        items = sign_request.request_item_ids.filtered(
            lambda item: item.partner_id == self.partner_id
            and item.state == 'sent'
        )
        item = items[:1] or sign_request.request_item_ids.filtered(
            lambda item: item.partner_id == self.partner_id
            and item.state in ('sent', 'completed')
        )[:1]
        if not item:
            item = sign_request.request_item_ids.filtered(
                lambda item: item.state == 'sent'
            )[:1]
        if not item:
            return False
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        ).rstrip('/')
        return '%s/sign/document/%s/%s?portal=1' % (
            base_url,
            sign_request.id,
            item.sudo().access_token,
        )

    def _attach_signed_document(self, sign_request):
        """Store completed Sign PDF on the document line."""
        self.ensure_one()
        if not sign_request or sign_request.state != 'signed':
            return False
        if self.attachment_id:
            return True

        if (
            not sign_request.completed_document
            and not sign_request.completed_document_attachment_ids
        ):
            try:
                sign_request._generate_completed_document()
            except Exception:
                return False

        Attachment = self.env['ir.attachment'].sudo()
        attachment = False
        completed = sign_request.completed_document_attachment_ids[:1]
        if completed:
            attachment = completed.copy({
                'name': _('%s - signed.pdf') % self.document_type_id.name,
                'res_model': self._name,
                'res_id': self.id,
            })
        elif sign_request.completed_document:
            attachment = Attachment.create({
                'name': _('%s - signed.pdf') % self.document_type_id.name,
                'datas': sign_request.completed_document,
                'res_model': self._name,
                'res_id': self.id,
                'mimetype': 'application/pdf',
                'type': 'binary',
            })
        if not attachment:
            return False
        vals = {'attachment_id': attachment.id}
        if self.state == 'rejected':
            vals.update({
                'state': 'draft',
                'rejection_reason': False,
            })
        self.write(vals)
        return True
