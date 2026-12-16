# -*- coding: utf-8 -*-

import logging
from urllib.parse import quote

from odoo import _, models

_logger = logging.getLogger(__name__)


class SignRequest(models.Model):
    _inherit = 'sign.request'

    def _get_supplier_document_lines(self):
        self.ensure_one()
        return self.env['supplier.document.line'].sudo().search([
            ('sign_request_id', '=', self.id),
        ])

    def _is_supplier_portal_sign_request(self):
        self.ensure_one()
        return bool(self._get_supplier_document_lines())

    def _get_supplier_portal_redirect_url(self):
        """Portal URL after signing a supplier document (relative path)."""
        self.ensure_one()
        if not self._is_supplier_portal_sign_request():
            return False
        message = quote(_('Document signed successfully.'))
        return '/my/supplier/documents?success=%s' % message

    def write(self, vals):
        res = super().write(vals)
        if vals.get('state') == 'signed':
            self._sync_supplier_document_lines()
        return res

    def _send_completed_document(self):
        """Ensure supplier lines get the signed PDF even if Sign mail fails.

        Sign calls ``_check_senders_validity`` before generating the PDF. When
        the request was created by a user without email (common on website),
        that check raises after the request is already ``signed``, leaving the
        portal line without ``attachment_id`` and blocking submit.
        """
        self.ensure_one()
        is_supplier = self._is_supplier_portal_sign_request()
        try:
            res = super()._send_completed_document()
        except Exception:
            if not is_supplier:
                raise
            _logger.exception(
                'Sign completed-document mail failed for request %s; '
                'continuing supplier document sync.',
                self.id,
            )
            if self.state == 'signed' and not self.completed_document:
                try:
                    self._generate_completed_document()
                except Exception:
                    _logger.exception(
                        'Could not generate completed Sign PDF for request %s',
                        self.id,
                    )
            res = None
        self._sync_supplier_document_lines()
        return res

    def _sync_supplier_document_lines(self):
        """Attach signed PDF to supplier document lines linked to this request."""
        for request in self.filtered(lambda req: req.state == 'signed'):
            for line in request._get_supplier_document_lines():
                try:
                    line._attach_signed_document(request)
                except Exception:
                    _logger.exception(
                        'Failed to attach signed document to supplier line %s',
                        line.id,
                    )

    def _get_next_supplier_portal_sign_item(self, current_item):
        """Next pending item for the same partner (multi-role templates)."""
        self.ensure_one()
        if not current_item:
            return self.env['sign.request.item']
        return self.request_item_ids.filtered(
            lambda item: item.partner_id == current_item.partner_id
            and item.state == 'sent'
            and item.id != current_item.id
        )[:1]
