# -*- coding: utf-8 -*-

import base64

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoHiringOnboardingDocument(models.Model):
    _name = 'bo.hiring.onboarding.document'
    _description = 'Hiring Onboarding Document'
    _order = 'sequence, id'

    name = fields.Char(string='Name', required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        index=True,
    )
    document_type = fields.Selection(
        [
            ('document', 'Document'),
            ('video', 'Video'),
            ('topic', 'Topic'),
            ('link', 'Link'),
        ],
        string='Type',
        required=True,
        default='document',
    )
    description = fields.Html(string='Description', translate=True)
    attachment_id = fields.Many2one(
        'ir.attachment',
        string='File',
        ondelete='restrict',
    )
    url = fields.Char(string='URL')
    requires_signature = fields.Boolean(
        string='Requires signature',
        default=False,
        help='When set, sending the onboarding pack creates a Sign request for this document.',
    )
    sign_template_id = fields.Many2one(
        'sign.template',
        string='Sign template',
        help='Optional. If empty and Requires signature is set, a Sign template '
             'is built from the attached PDF.',
    )

    @api.constrains('document_type', 'attachment_id', 'url', 'requires_signature', 'sign_template_id')
    def _check_payload(self):
        for document in self:
            if document.document_type in ('document', 'video') and not document.attachment_id:
                if not (document.requires_signature and document.sign_template_id):
                    raise UserError(_(
                        'Onboarding item "%s" needs a file.'
                    ) % document.name)
            if document.document_type == 'link' and not document.url:
                raise UserError(_(
                    'Onboarding item "%s" needs a URL.'
                ) % document.name)
            if document.requires_signature and not document.sign_template_id:
                attachment = document.attachment_id
                mimetype = (attachment.mimetype or '') if attachment else ''
                name = (attachment.name or '') if attachment else ''
                is_pdf = (
                    'pdf' in mimetype.lower()
                    or name.lower().endswith('.pdf')
                )
                if not is_pdf:
                    raise UserError(_(
                        'Onboarding item "%s" is marked for signature: attach a PDF '
                        'or select a Sign template.'
                    ) % document.name)

    @api.model
    def _documents_for_company(self, company):
        return self.search([
            ('active', '=', True),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
        ])

    def _bo_hiring_attachment_copies(self):
        """Copy files so sending the pack does not move the configured attachment."""
        copies = self.env['ir.attachment']
        # Signature docs are delivered via Sign, not as mail attachments.
        for attachment in self.filtered(lambda doc: not doc.requires_signature).attachment_id:
            copies |= attachment.copy({
                'res_model': False,
                'res_id': 0,
            })
        return copies

    def _bo_hiring_resolve_sign_template(self):
        """Return a Sign template for this onboarding document."""
        self.ensure_one()
        if not self.requires_signature:
            return self.env['sign.template']
        if self.sign_template_id:
            return self.sign_template_id
        if not self.attachment_id or not self.attachment_id.datas:
            raise UserError(_(
                'Onboarding item "%s" needs a Sign template or a PDF file.'
            ) % self.name)
        datas = self.attachment_id.datas
        if isinstance(datas, str):
            datas_b64 = datas
        else:
            datas_b64 = base64.b64encode(datas).decode()
        attachment = self.env['ir.attachment'].create({
            'name': self.attachment_id.name or ('%s.pdf' % (self.name or 'document')),
            'type': 'binary',
            'datas': datas_b64,
            'mimetype': 'application/pdf',
        })
        template = self.env['sign.template'].create({
            'attachment_id': attachment.id,
        })
        role = (
            self.env.ref('sign.sign_item_role_employee', raise_if_not_found=False)
            or self.env.ref('sign.sign_item_role_default', raise_if_not_found=False)
        )
        signature_type = self.env.ref(
            'sign.sign_item_type_signature', raise_if_not_found=False,
        )
        if role and signature_type:
            self.env['sign.item'].create({
                'template_id': template.id,
                'type_id': signature_type.id,
                'responsible_id': role.id,
                'page': 1,
                'posX': 0.08,
                'posY': 0.78,
                'width': 0.38,
                'height': 0.07,
                'name': ' ',
            })
        return template
