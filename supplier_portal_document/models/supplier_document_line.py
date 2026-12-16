# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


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
    company_id = fields.Many2one(
        related='partner_id.company_id',
        store=True,
        index=True,
    )

    _sql_constraints = [
        (
            'partner_document_type_unique',
            'unique(partner_id, document_type_id)',
            'Each document type can only be assigned once per supplier.',
        ),
    ]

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
            record.write({
                'state': 'rejected',
                'rejection_reason': reason,
                'attachment_id': False,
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
