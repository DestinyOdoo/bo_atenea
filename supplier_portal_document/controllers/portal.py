# -*- coding: utf-8 -*-

import base64
import logging

from odoo import _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import content_disposition, request

from odoo.addons.portal.controllers.portal import CustomerPortal

_logger = logging.getLogger(__name__)


class SupplierDocumentPortal(CustomerPortal):

    def _get_portal_partner(self):
        """Prepare partner for document upload (supplier + lines)."""
        partner = request.env.user.partner_id.sudo().with_context(
            website_id=request.website.id if request.website else False,
        )
        partner._ensure_supplier_portal_ready()
        return partner

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'supplier_document_count' in counters:
            partner = request.env.user.partner_id.sudo().with_context(
                website_id=request.website.id if request.website else False,
            )
            partner._ensure_supplier_portal_ready()
            values['supplier_document_count'] = len(
                partner._get_applicable_document_lines()
            )
        return values

    @http.route(
        ['/my/supplier/documents'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_supplier_documents(self, **kwargs):
        partner = self._get_portal_partner()
        partner._ensure_signed_document_attachments()

        lines = partner._get_applicable_document_lines().sorted(
            key=lambda line: (line.document_type_id.sequence, line.document_type_id.id),
        )
        missing_required = partner._get_missing_required_documents()
        rejected_lines = lines.filtered(lambda line: line.state == 'rejected')
        sign_urls = {
            line.id: line.get_portal_sign_url()
            for line in lines.filtered(
                lambda line: line.requires_signature and not line.is_signed
            )
        }
        values = {
            'page_name': 'supplier_documents',
            'partner': partner,
            'document_lines': lines,
            'rejected_lines': rejected_lines,
            'missing_required': missing_required,
            'sign_urls': sign_urls,
            'can_submit': partner._can_submit_documentation_for_review(),
            'can_upload': partner.documentation_status != 'validated',
            'error_message': kwargs.get('error'),
            'success_message': kwargs.get('success'),
        }
        return request.render(
            'supplier_portal_document.portal_supplier_documents',
            values,
        )

    @http.route(
        ['/my/supplier/documents/upload'],
        type='http',
        auth='user',
        website=True,
        methods=['POST'],
        csrf=True,
    )
    def portal_supplier_document_upload(self, line_id, **post):
        partner = self._get_portal_partner()

        try:
            line = request.env['supplier.document.line'].browse(int(line_id))
            if line.partner_id != partner:
                raise AccessError(_('You can only upload your own documents.'))
            if line not in partner._get_applicable_document_lines():
                raise AccessError(_(
                    'This document does not apply to your company.'
                ))

            if line.requires_signature:
                raise UserError(_(
                    'This document must be signed electronically. '
                    'Use the Sign button instead of uploading a file.'
                ))

            upload = post.get('document_file')
            if not upload:
                return request.redirect(
                    '/my/supplier/documents?error=%s'
                    % _('Please select a file to upload.')
                )

            file_content = upload.read()
            attachment = request.env['ir.attachment'].sudo().create({
                'name': upload.filename,
                'datas': base64.b64encode(file_content),
                'res_model': 'supplier.document.line',
                'res_id': line.id,
                'type': 'binary',
            })
            if line.attachment_id:
                line.attachment_id.sudo().unlink()
            line.write({
                'attachment_id': attachment.id,
                'state': (
                    'draft'
                    if partner.documentation_status == 'pending'
                    else 'uploaded'
                ),
                'rejection_reason': False,
            })

            return request.redirect(
                '/my/supplier/documents?success=%s'
                % _('Document uploaded successfully.')
            )
        except (AccessError, UserError, ValueError) as exc:
            _logger.warning('Supplier document upload failed: %s', exc)
            return request.redirect(
                '/my/supplier/documents?error=%s' % exc
            )

    @http.route(
        ['/my/supplier/documents/download/<int:line_id>'],
        type='http',
        auth='user',
        website=True,
    )
    def portal_supplier_document_download(self, line_id, **kwargs):
        """Download attachment for portal user (own document lines only)."""
        partner = self._get_portal_partner()
        line = request.env['supplier.document.line'].browse(line_id)
        if not line.exists() or line.partner_id != partner:
            return request.redirect(
                '/my/supplier/documents?error=%s'
                % _('You can only download your own documents.')
            )
        attachment = line.attachment_id.sudo()
        if not attachment or not attachment.datas:
            return request.redirect(
                '/my/supplier/documents?error=%s'
                % _('File not found.')
            )
        file_content = base64.b64decode(attachment.datas)
        filename = attachment.name or 'document'
        mimetype = attachment.mimetype or 'application/octet-stream'
        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', mimetype),
                ('Content-Disposition', content_disposition(filename)),
                ('Content-Length', len(file_content)),
            ],
        )

    @http.route(
        ['/my/supplier/documents/submit'],
        type='http',
        auth='user',
        website=True,
        methods=['POST'],
        csrf=True,
    )
    def portal_supplier_document_submit(self, **post):
        partner = self._get_portal_partner()

        try:
            partner.action_submit_documentation_for_review()
            return request.redirect(
                '/my/supplier/documents?success=%s'
                % _('Documentation submitted for review.')
            )
        except UserError as exc:
            return request.redirect(
                '/my/supplier/documents?error=%s' % exc
            )
