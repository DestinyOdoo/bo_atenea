# -*- coding: utf-8 -*-

import logging
from datetime import date, datetime

from odoo import fields
from odoo.tools.float_utils import float_compare

from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
    BoSupplierAutomationProcessor,
)

_logger = logging.getLogger(__name__)

STOPWORDS = {
    'de', 'la', 'el', 'en', 'y', 'por', 'al', 'del', 'los', 'las',
    'un', 'una', 'the', 'of', 'and', 'for', 'servicio', 'servicios',
    'producto', 'productos',
}


class BoSupplierAutomationPortalProcessor(BoSupplierAutomationProcessor):
    """Portal-only checks: vendor, amount, current month, concept and company."""

    def _get_po_rejection_notify_xmlids(self):
        xmlids = super()._get_po_rejection_notify_xmlids()
        xmlids.update({
            'bo_supplier_automation_extended.fail_reason_po_supplier_mismatch',
            'bo_supplier_automation_extended.fail_reason_po_amount_mismatch',
            'bo_supplier_automation_extended.fail_reason_po_product_mismatch',
            'bo_supplier_automation_extended.fail_reason_po_date_not_current_month',
        })
        return xmlids

    def _validate_purchase_order_context(self, parsed_data, target_company):
        result = super()._validate_purchase_order_context(parsed_data, target_company)
        if result is False:
            return False
        if self.mail_log.source != 'portal':
            return True
        purchase_order = self.mail_log.purchase_order_id
        if not purchase_order:
            return True
        return self._validate_portal_document_against_po(
            purchase_order.sudo(), parsed_data, target_company,
        )

    def _validate_portal_document_against_po(self, purchase_order, parsed_data, target_company):
        if not self._portal_supplier_matches_po(purchase_order, parsed_data):
            return False
        if purchase_order.company_id != target_company:
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_company_mismatch',
                'The document is addressed to %(doc)s but purchase order '
                '%(po)s belongs to %(company)s.',
                {
                    'doc': target_company.display_name,
                    'po': purchase_order.name,
                    'company': purchase_order.company_id.display_name,
                },
            )
        if not self._portal_company_name_matches(purchase_order, parsed_data, target_company):
            return False
        if not self._portal_dates_are_current_month(parsed_data):
            return False
        if not self._portal_amount_matches_po(purchase_order, parsed_data):
            return False
        if not self._portal_concept_matches_po(purchase_order, parsed_data):
            return False
        return True

    def _portal_supplier_matches_po(self, purchase_order, parsed_data):
        po_partner = purchase_order.partner_id.commercial_partner_id
        portal_partner = self.mail_log.portal_partner_id.commercial_partner_id
        if (
            portal_partner
            and po_partner
            and portal_partner != po_partner
            and self._is_portal_user(self.mail_log.create_uid)
        ):
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_supplier_mismatch',
                'The portal user (%(user)s) is not the vendor of purchase '
                'order %(po)s (%(vendor)s).',
                {
                    'user': portal_partner.display_name,
                    'po': purchase_order.name,
                    'vendor': po_partner.display_name,
                },
            )

        po_vat = po_partner.vat or purchase_order.partner_id.vat
        doc_vat = parsed_data.get('supplier_vat')
        if po_vat and doc_vat and self._vats_match(po_vat, doc_vat):
            return True
        if po_vat and doc_vat and not self._vats_match(po_vat, doc_vat):
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_vat_mismatch',
                'The supplier on the document (%(doc)s) is not the vendor '
                'of purchase order %(po)s (%(vendor)s).',
                {
                    'doc': parsed_data.get('supplier_name') or doc_vat or '-',
                    'po': purchase_order.name,
                    'vendor': po_partner.display_name,
                },
            )

        doc_name = self._normalize_match_text(parsed_data.get('supplier_name') or '')
        po_name = self._normalize_match_text(po_partner.name or '')
        if doc_name and po_name and (
            self._texts_match(doc_name, po_name)
            or self._portal_token_overlap(doc_name, po_name) >= 0.45
        ):
            return True
        return self._fail_i18n(
            'bo_supplier_automation_extended.fail_reason_po_supplier_mismatch',
            'The supplier on the document (%(doc)s) does not match the '
            'vendor of purchase order %(po)s (%(vendor)s).',
            {
                'doc': parsed_data.get('supplier_name') or doc_vat or '-',
                'po': purchase_order.name,
                'vendor': po_partner.display_name,
            },
        )

    def _is_portal_user(self, user):
        if not user:
            return False
        return user.has_group('base.group_portal')

    def _portal_company_name_matches(self, purchase_order, parsed_data, target_company):
        doc_name = self._normalize_match_text(parsed_data.get('customer_name') or '')
        if not doc_name:
            return True
        company_names = [
            purchase_order.company_id.name,
            target_company.name,
            purchase_order.company_id.display_name,
        ]
        for name in company_names:
            norm = self._normalize_match_text(name or '')
            if norm and (
                self._texts_match(doc_name, norm)
                or self._portal_token_overlap(doc_name, norm) >= 0.4
            ):
                return True
        synonyms = self.env['bo.supplier.automation.company.synonym'].sudo().search([
            ('active', '=', True),
            ('company_id', '=', purchase_order.company_id.id),
        ])
        for synonym in synonyms:
            norm = self._normalize_match_text(synonym.name or '')
            if norm and (
                self._texts_match(doc_name, norm)
                or self._portal_token_overlap(doc_name, norm) >= 0.4
            ):
                return True
        return self._fail_i18n(
            'bo_supplier_automation.fail_reason_po_company_mismatch',
            'The company on the document (%(doc)s) is not the company of '
            'purchase order %(po)s (%(company)s).',
            {
                'doc': parsed_data.get('customer_name') or '-',
                'po': purchase_order.name,
                'company': purchase_order.company_id.display_name,
            },
        )

    def _portal_dates_are_current_month(self, parsed_data):
        today = fields.Date.context_today(self.mail_log)
        document_date = self._portal_to_date(parsed_data.get('invoice_date'))
        upload_date = self._portal_to_date(
            self.mail_log.date_received or fields.Datetime.now(),
        ) or today
        if document_date and not self._portal_same_month(document_date, today):
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_date_not_current_month',
                'The document date (%(doc)s) must be in the current month '
                '(%(month)s).',
                {
                    'doc': document_date,
                    'month': today.strftime('%Y-%m'),
                },
            )
        if upload_date and not self._portal_same_month(upload_date, today):
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_date_not_current_month',
                'The upload date (%(upload)s) must be in the current month '
                '(%(month)s).',
                {
                    'upload': upload_date,
                    'month': today.strftime('%Y-%m'),
                },
            )
        return True

    def _portal_to_date(self, value):
        if not value:
            return False
        if isinstance(value, datetime):
            return fields.Datetime.context_timestamp(
                self.mail_log, fields.Datetime.to_datetime(value),
            ).date()
        if isinstance(value, date):
            return value
        text = str(value).strip()
        if not text:
            return False
        try:
            return fields.Date.from_string(text[:10])
        except (ValueError, TypeError):
            try:
                return fields.Datetime.context_timestamp(
                    self.mail_log, fields.Datetime.from_string(text),
                ).date()
            except (ValueError, TypeError):
                return False

    def _portal_same_month(self, left, right):
        return bool(left and right and left.year == right.year and left.month == right.month)

    def _portal_document_amount(self, parsed_data):
        lines = parsed_data.get('lines') or []
        line_total = 0.0
        for line in lines:
            subtotal = line.get('subtotal')
            if subtotal in (None, ''):
                quantity = line.get('quantity') or 1.0
                price_unit = line.get('price_unit') or 0.0
                subtotal = quantity * price_unit
            try:
                line_total += float(subtotal or 0.0)
            except (TypeError, ValueError):
                continue
        try:
            header_total = float(parsed_data.get('amount_total') or 0.0)
        except (TypeError, ValueError):
            header_total = 0.0
        return line_total or header_total, header_total

    def _portal_amount_matches_po(self, purchase_order, parsed_data):
        line_total, header_total = self._portal_document_amount(parsed_data)
        po_untaxed = purchase_order.amount_untaxed
        po_total = purchase_order.amount_total
        candidates = [value for value in (line_total, header_total) if value]
        expected = [value for value in (po_untaxed, po_total) if value or value == 0.0]
        if not candidates:
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_amount_mismatch',
                'The document has no amount to compare against purchase '
                'order %(po)s (subtotal %(untaxed)s).',
                {
                    'po': purchase_order.name,
                    'untaxed': po_untaxed,
                },
            )
        currency = purchase_order.currency_id
        precision = currency.decimal_places if currency else 2
        for doc_amount in candidates:
            for po_amount in expected:
                if float_compare(doc_amount, po_amount, precision_digits=precision) == 0:
                    return True
        return self._fail_i18n(
            'bo_supplier_automation_extended.fail_reason_po_amount_mismatch',
            'The document amount (%(doc)s) does not match the purchase '
            'order %(po)s subtotal (%(untaxed)s) or total (%(total)s).',
            {
                'doc': line_total or header_total,
                'po': purchase_order.name,
                'untaxed': po_untaxed,
                'total': po_total,
            },
        )

    def _portal_concept_matches_po(self, purchase_order, parsed_data):
        po_lines = purchase_order.order_line.filtered(
            lambda line: not line.display_type and line.product_id,
        )
        if not po_lines:
            return True
        doc_lines = parsed_data.get('lines') or []
        concepts = [
            (line.get('name') or '', line.get('code') or '')
            for line in doc_lines
            if (line.get('name') or line.get('code'))
        ]
        if not concepts:
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_product_mismatch',
                'The document has no concept/product to compare against '
                'purchase order %(po)s.',
                {'po': purchase_order.name},
            )
        unmatched = []
        for name, code in concepts:
            if self._portal_concept_matches_po_lines(purchase_order, po_lines, name, code):
                continue
            unmatched.append(name or code)
        if unmatched:
            return self._fail_i18n(
                'bo_supplier_automation_extended.fail_reason_po_product_mismatch',
                'The document concept (%(concept)s) does not match the '
                'product(s) of purchase order %(po)s (%(products)s).',
                {
                    'concept': ', '.join(unmatched),
                    'po': purchase_order.name,
                    'products': ', '.join(po_lines.mapped('product_id.display_name')),
                },
            )
        return True

    def _portal_concept_matches_po_lines(self, purchase_order, po_lines, name, code):
        partner = purchase_order.partner_id
        company = purchase_order.company_id
        matched_product = self._match_supplier_product(
            partner, company, name=name, code=code,
        )
        if matched_product and matched_product in po_lines.mapped('product_id'):
            return True
        concept = self._normalize_match_text('%s %s' % (name or '', code or ''))
        concept_code = self._normalize_match_code(code)
        for po_line in po_lines:
            product = po_line.product_id
            candidates = [
                product.display_name,
                product.name,
                product.default_code or '',
                po_line.name,
            ]
            seller = product.seller_ids.filtered(
                lambda rec: rec.partner_id == partner.commercial_partner_id
                and (not rec.company_id or rec.company_id == company)
            )[:1]
            if seller:
                candidates.extend([seller.product_name or '', seller.product_code or ''])
            for candidate in candidates:
                if not candidate:
                    continue
                if concept_code and self._normalize_match_code(candidate) == concept_code:
                    return True
                left = self._normalize_match_text(candidate)
                if self._texts_match(left, concept):
                    return True
                if self._product_name_match_score(concept, candidate) >= 750:
                    return True
                if self._portal_token_overlap(left, concept) >= 0.3:
                    return True
                if self._portal_has_shared_keyword(left, concept):
                    return True
        return False

    def _portal_token_overlap(self, left, right):
        left_tokens = set(self._normalize_match_text(left).split()) - STOPWORDS
        right_tokens = set(self._normalize_match_text(right).split()) - STOPWORDS
        if not left_tokens or not right_tokens:
            return 0.0
        return len(left_tokens & right_tokens) / float(max(len(left_tokens), len(right_tokens)))

    def _portal_has_shared_keyword(self, left, right):
        left_tokens = {
            token for token in self._normalize_match_text(left).split()
            if token not in STOPWORDS and len(token) >= 5
        }
        right_tokens = {
            token for token in self._normalize_match_text(right).split()
            if token not in STOPWORDS and len(token) >= 5
        }
        return bool(left_tokens and right_tokens and left_tokens & right_tokens)
