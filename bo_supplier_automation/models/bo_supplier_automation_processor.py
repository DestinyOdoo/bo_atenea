# -*- coding: utf-8 -*-

import base64
import json
import logging
import re
import zipfile
from datetime import date
from io import BytesIO

import requests
from requests.exceptions import ConnectTimeout, ReadTimeout
from lxml import etree

from odoo import _, fields
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

from .bo_supplier_automation_jorels import BoSupplierAutomationJorelsService
from .gemini_utils import (
    GEMINI_TAX_REVIEW_PROMPT,
    GEMINI_TIMEOUT_PARAM,
    build_account_expert_appendix,
    build_tax_expert_appendix,
    format_account_catalog_text,
    format_analytic_catalog_text,
    format_missing_taxes_message,
    format_missing_taxes_advisory,
    format_tax_catalog_text,
    get_gemini_auditor_prompt,
    get_gemini_auditor_system_instruction,
    get_gemini_extraction_prompt,
    get_gemini_system_instruction,
    is_auditor_enabled,
    is_require_matched_taxes,
    normalize_document_kind,
    normalize_invoice_lines,
    normalize_missing_taxes,
    normalize_tax_requests,
    parse_auditor_response,
    parse_gemini_pdf_response,
    _as_bool,
)

EXPENSE_ACCOUNT_TYPES = (
    'expense',
    'expense_direct_cost',
    'expense_depreciation',
)
COST_CENTER_HINT_PATTERNS = (
    r'centro\s*de\s*costos?\s*[:\-]\s*(.+)',
    r'centros?\s*de\s*costo\s*[:\-]\s*(.+)',
    r'ceco\s*[:\-]\s*(.+)',
    r'c\.?\s*c\.?\s*[:\-]\s*(.+)',
    r'cost\s*center\s*[:\-]\s*(.+)',
    r'analytic(?:\s*account)?\s*[:\-]\s*(.+)',
)
# Email routing: "Empresa: Destiny US" overrides the PDF/XML receiver company.
COMPANY_ROUTING_HINT_PATTERNS = (
    r'empresa\s*destino\s*[:\-]\s*(.+)',
    r'compa[nñ][ií]a\s*destino\s*[:\-]\s*(.+)',
    r'empresa\s*[:\-]\s*(.+)',
    r'compa[nñ][ií]a\s*[:\-]\s*(.+)',
    r'company\s*[:\-]\s*(.+)',
    r'billing\s*(?:entity|company)\s*[:\-]\s*(.+)',
    r'entidad\s*[:\-]\s*(.+)',
)

_logger = logging.getLogger(__name__)

IMAGE_MIME_BY_EXT = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.heic': 'image/heic',
    '.heif': 'image/heif',
}
TEXT_MIME_BY_EXT = {
    '.txt': 'text/plain',
    '.docx': (
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    ),
    '.doc': 'application/msword',
}
VALID_IMAGE_MIMETYPES = frozenset(IMAGE_MIME_BY_EXT.values())
VALID_TEXT_MIMETYPES = frozenset(TEXT_MIME_BY_EXT.values()) | frozenset({
    'text/plain',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
})
VALID_EXTENSIONS = (
    ('.pdf', '.xml', '.zip')
    + tuple(IMAGE_MIME_BY_EXT)
    + tuple(TEXT_MIME_BY_EXT)
)
VALID_MIMETYPES = (
    'application/pdf',
    'application/xml',
    'text/xml',
    'application/zip',
    'application/x-zip-compressed',
) + tuple(VALID_IMAGE_MIMETYPES) + tuple(VALID_TEXT_MIMETYPES)
# Skip Outlook logos / firmas; a real photo of a bill is typically larger.
MIN_GEMINI_IMAGE_BYTES = 15 * 1024
SIGNATURE_IMAGE_NAME_RE = re.compile(
    r'(^image\d+\.(png|jpe?g|gif|webp)$)|(^logo)|(^firma)|signature|sello',
    re.I,
)
UBL_NS = {
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
}
DEFAULT_UVT_AMOUNT = '49799'
SUPPORT_DOCUMENT_TYPE_CODES = {'05', '20'}
# Fallback only if no configurable priorities exist yet.
DOCUMENT_FILENAME_KEYWORDS_FALLBACK = (
    ('cuenta de cobro', 100, 'contains'),
    ('cc', 95, 'starts_with'),
    ('documento soporte', 90, 'contains'),
    ('factura', 80, 'contains'),
    ('invoice', 80, 'contains'),
    ('recibo', 70, 'contains'),
    ('receipt', 70, 'contains'),
    ('billing', 60, 'contains'),
    ('bill', 50, 'whole_word'),
)
MONTH_NAME_TOKENS = frozenset({
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
    'agosto', 'septiembre', 'setiembre', 'octubre', 'noviembre', 'diciembre',
    'ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'sept',
    'oct', 'nov', 'dic',
    'january', 'february', 'march', 'april', 'may', 'june', 'july',
    'august', 'september', 'october', 'november', 'december',
    'jan', 'feb', 'mar', 'apr', 'jun', 'jul', 'aug', 'sep', 'sept',
    'oct', 'nov', 'dec',
})
YEAR_TOKEN_RE = re.compile(r'^(19|20)\d{2}$')


class BoSupplierAutomationProcessor:
    """Processing helpers for supplier mail automation."""

    def __init__(self, env, mail_log):
        self.env = env
        self.mail_log = mail_log
        self.company_env = env

    def _get_param(self, key, default=None):
        return self.env['ir.config_parameter'].sudo().get_param(key, default)

    def _get_fail_reason(self, xmlid):
        return self.env.ref(xmlid, raise_if_not_found=False)

    def _get_po_rejection_notify_xmlids(self):
        """Fail reasons that notify the supplier when the log is tied to a PO.

        Gemini / connection errors must never be listed here.
        """
        return {
            'bo_supplier_automation.fail_reason_po_company_mismatch',
            'bo_supplier_automation.fail_reason_po_vat_mismatch',
        }

    def _is_gemini_fail_xmlid(self, xmlid):
        return xmlid in {
            'bo_supplier_automation.fail_reason_gemini_error',
            'bo_supplier_automation.fail_reason_gemini_quota',
            'bo_supplier_automation.fail_reason_gemini_payment',
        }

    def _is_rejection_notify_enabled(self):
        return self._get_param(
            'bo_supplier_automation.rejection_notify_enabled',
            'True',
        ) == 'True'

    def _get_rejection_mail_template(self):
        params = self.env['ir.config_parameter'].sudo()
        raw_id = params.get_param(
            'bo_supplier_automation.rejection_mail_template_id',
        )
        Template = self.env['mail.template'].sudo()
        if raw_id:
            try:
                template = Template.browse(int(raw_id))
                if template.exists():
                    return template
            except (TypeError, ValueError):
                pass
        return self.env.ref(
            'bo_supplier_automation.mail_template_po_document_rejected',
            raise_if_not_found=False,
        )

    def _get_rejection_notify_partner(self, purchase_order):
        partner = (
            self.mail_log.portal_partner_id
            or purchase_order.partner_id
        )
        if partner:
            partner = partner.sudo()
            if partner.email:
                return partner
            commercial = partner.commercial_partner_id
            if commercial and commercial.email:
                return commercial
        vendor = purchase_order.partner_id.sudo()
        if vendor.email:
            return vendor
        if vendor.commercial_partner_id.email:
            return vendor.commercial_partner_id
        return vendor

    def _get_rejection_content_lang(self, purchase_order, partner=False):
        """Language for rejection emails and chatter notes.

        Prefer the supplier/company language. If none is set, default to
        Spanish (not the cron/admin user language, which is often English).
        """
        Lang = self.env['res.lang'].sudo()
        candidates = [
            partner.lang if partner else False,
            purchase_order.partner_id.lang if purchase_order else False,
            purchase_order.company_id.partner_id.lang if purchase_order else False,
            'es_419',
            'es_CO',
            'es',
            self.env.user.lang,
        ]
        for code in candidates:
            if not code:
                continue
            if Lang.search([('code', '=', code), ('active', '=', True)], limit=1):
                return code
        return 'es_419'

    def _rejection_translate(self, lang, source):
        """Translate a source string in the given language.

        Looks up code translations in both supplier automation modules so
        portal rejection details (extended) resolve even when called from base.

        Do not use ``env.with_context`` / ``env._`` here: in Odoo 17
        ``Environment`` has neither ``with_context`` nor ``_`` (those APIs
        are recordset / Odoo 18+). A crash here used to mask the real
        portal validation fail reason as a Gemini processing error.
        """
        if not source:
            return source
        try:
            from odoo.tools.translate import code_translations
            for module in (
                'bo_supplier_automation_extended',
                'bo_supplier_automation',
            ):
                translated = code_translations.get_python_translations(
                    module, lang,
                ).get(source)
                if translated:
                    return translated
        except Exception:
            _logger.debug(
                'code_translations lookup failed for lang=%s', lang,
                exc_info=True,
            )
        return source

    def _translate_fail_description(self, source, params=None):
        """Translate fail details in supplier/content language (not cron lang)."""
        purchase_order = self.mail_log.purchase_order_id
        partner = False
        if purchase_order:
            partner = self._get_rejection_notify_partner(purchase_order.sudo())
        lang = self._get_rejection_content_lang(purchase_order, partner)
        text = self._rejection_translate(lang, source)
        if params is None:
            return text
        return text % params

    def _fail_i18n(self, xmlid, source, params=None):
        """Fail using an English msgid translated for the rejection language."""
        return self._fail(xmlid, self._translate_fail_description(source, params))

    def _notify_po_validation_rejection(self, xmlid, description):
        """Email the supplier and leave a note on the purchase order chatter."""
        if self._is_gemini_fail_xmlid(xmlid):
            return
        if xmlid not in self._get_po_rejection_notify_xmlids():
            return
        purchase_order = self.mail_log.purchase_order_id
        if not purchase_order:
            return
        if not self._is_rejection_notify_enabled():
            return

        purchase_order = purchase_order.sudo()
        partner = self._get_rejection_notify_partner(purchase_order)
        lang = self._get_rejection_content_lang(purchase_order, partner)
        reason = self._get_fail_reason(xmlid)
        reason_name = (
            reason.with_context(lang=lang).display_name if reason else xmlid
        )
        description = (description or '').strip()
        email_to = (partner.email or '').strip() if partner else ''
        template = self._get_rejection_mail_template()

        if not email_to:
            note = self._rejection_translate(
                lang,
                'Rejection notification was not sent: supplier has no email '
                'address.<br/><b>Reason:</b> %(reason)s<br/>%(details)s',
            ) % {
                'reason': reason_name,
                'details': description or '-',
            }
            purchase_order.message_post(body=note, subtype_xmlid='mail.mt_note')
            self.mail_log.message_post(body=note, subtype_xmlid='mail.mt_note')
            return

        if not template:
            note = self._rejection_translate(
                lang,
                'Rejection notification was not sent: mail template is missing.'
                '<br/><b>Reason:</b> %(reason)s<br/>%(details)s',
            ) % {
                'reason': reason_name,
                'details': description or '-',
            }
            purchase_order.message_post(body=note, subtype_xmlid='mail.mt_note')
            self.mail_log.message_post(body=note, subtype_xmlid='mail.mt_note')
            return

        try:
            template.sudo().with_context(
                lang=lang,
                rejection_reason_name=reason_name,
                rejection_description=description,
                mail_log_id=self.mail_log.id,
            ).send_mail(
                purchase_order.id,
                force_send=True,
                email_values={
                    'email_to': email_to,
                    'recipient_ids': [],
                },
            )
            note = self._rejection_translate(
                lang,
                'Rejection email sent to supplier <b>%(partner)s</b> '
                '(%(email)s).<br/><b>Template:</b> %(template)s<br/>'
                '<b>Reason:</b> %(reason)s<br/>%(details)s',
            ) % {
                'partner': partner.display_name,
                'email': email_to,
                'template': template.with_context(lang=lang).display_name,
                'reason': reason_name,
                'details': description or '-',
            }
            purchase_order.message_post(body=note, subtype_xmlid='mail.mt_note')
            self.mail_log.message_post(body=note, subtype_xmlid='mail.mt_note')
        except Exception as exc:
            _logger.exception(
                'Failed to send PO rejection email for mail log %s',
                self.mail_log.id,
            )
            note = self._rejection_translate(
                lang,
                'Rejection email to %(email)s failed: %(error)s<br/>'
                '<b>Reason:</b> %(reason)s<br/>%(details)s',
            ) % {
                'email': email_to,
                'error': str(exc),
                'reason': reason_name,
                'details': description or '-',
            }
            purchase_order.message_post(body=note, subtype_xmlid='mail.mt_note')
            self.mail_log.message_post(body=note, subtype_xmlid='mail.mt_note')

    def _fail(self, xmlid, description):
        reason = self._get_fail_reason(xmlid)
        self.mail_log.write({
            'state': 'failed',
            'fail_reason_id': reason.id if reason else False,
            'fail_description': description,
            'processing_finished': fields.Datetime.now(),
        })
        try:
            self._notify_po_validation_rejection(xmlid, description)
        except Exception:
            _logger.exception(
                'PO rejection notify crashed for mail log %s',
                self.mail_log.id,
            )
        return False

    def _normalize_vat(self, vat):
        """NIT base digits (before '-', punctuation ignored). Used for searches."""
        return self._vat_base(vat)

    def _vat_plain(self, vat):
        return str(vat or '').strip()

    def _vat_digits(self, vat):
        """All digits, including DV if it was stored without a hyphen."""
        return re.sub(r'[^0-9]', '', self._vat_plain(vat))

    def _vat_base(self, vat):
        """Digits before '-'. If there is no hyphen, all digits."""
        text = self._vat_plain(vat)
        if '-' in text:
            text = text.split('-', 1)[0]
        return re.sub(r'[^0-9]', '', text)

    def _vat_dv(self, vat):
        text = self._vat_plain(vat)
        if '-' not in text:
            return ''
        return re.sub(r'[^0-9]', '', text.split('-', 1)[1])

    def _vat_match_keys(self, vat):
        """Comparable NIT forms: with hyphen, without hyphen, base, all digits."""
        keys = set()
        plain = self._vat_plain(vat).lower().replace(' ', '')
        if plain:
            keys.add(plain)
            keys.add(plain.replace('.', '').replace(',', ''))
        digits = self._vat_digits(vat)
        base = self._vat_base(vat)
        dv = self._vat_dv(vat)
        if digits:
            keys.add(digits)
        if base:
            keys.add(base)
            if dv:
                keys.add('%s-%s' % (base, dv))
                keys.add(base + dv)
            elif len(digits) == len(base) + 1 and digits.startswith(base):
                keys.add('%s-%s' % (base, digits[-1]))
            elif '-' not in self._vat_plain(vat) and len(digits) >= 10:
                # 9-digit NIT + DV stored without hyphen
                keys.add(digits[:-1])
                keys.add('%s-%s' % (digits[:-1], digits[-1]))
        return {key for key in keys if key}

    def _vats_match(self, vat_a, vat_b):
        """True if any NIT form matches (with/without hyphen, with/without DV)."""
        keys_a = self._vat_match_keys(vat_a)
        keys_b = self._vat_match_keys(vat_b)
        return bool(keys_a and keys_b and keys_a & keys_b)

    def _find_company_by_vat(self, vat):
        """Match company by NIT digits only (exact, ignoring punctuation/DV format)."""
        normalized = self._normalize_vat(vat)
        if not normalized:
            return self.env['res.company']
        companies = self.env['res.company'].sudo().search([])
        for company in companies:
            if self._vats_match(company.vat, vat):
                return company
        synonyms = self.env['bo.supplier.automation.company.synonym'].sudo().search([
            ('active', '=', True),
        ])
        for synonym in synonyms:
            if self._vats_match(synonym.vat, vat):
                return synonym.company_id
        return self.env['res.company']

    def _find_company_by_exact_name(self, name, include_synonyms=True):
        """Match company by exact legal/trade name (normalized).

        Always checks ``res.company`` first. Synonyms are optional and only
        consulted when ``include_synonyms`` is True and no company matched.
        """
        norm_name = self._normalize_match_text(name)
        if not norm_name or len(norm_name) < 3:
            return self.env['res.company']

        companies = self.env['res.company'].sudo().search([])
        for company in companies:
            if self._normalize_match_text(company.name) == norm_name:
                return company

        if not include_synonyms:
            return self.env['res.company']
        return self._find_company_by_exact_synonym(name)

    def _find_company_by_exact_synonym(self, name):
        """Match company only via exact active synonym labels (normalized)."""
        norm_name = self._normalize_match_text(name)
        if not norm_name or len(norm_name) < 3:
            return self.env['res.company']
        synonyms = self.env['bo.supplier.automation.company.synonym'].sudo().search([
            ('active', '=', True),
        ])
        for synonym in synonyms:
            synonym_name = self._normalize_match_text(synonym.name)
            if synonym_name and synonym_name == norm_name and synonym.company_id:
                return synonym.company_id
        return self.env['res.company']

    def _find_company_by_name(self, name):
        """Backward-compatible name lookup: exact match only."""
        return self._find_company_by_exact_name(name)

    def _company_unique_containment_match(self, hint, *, use_synonyms=False):
        """Unique containment match on company names or synonym labels.

        Returns a company only when exactly one candidate contains (or is
        contained by) the hint with a fragment of at least 4 characters.
        Exact equality is handled by the dedicated exact helpers; this method
        only considers proper containment.
        """
        norm_hint = self._normalize_match_text(hint)
        if not norm_hint or len(norm_hint) < 3:
            return self.env['res.company']

        candidates = self.env['res.company']
        if use_synonyms:
            synonyms = self.env['bo.supplier.automation.company.synonym'].sudo().search([
                ('active', '=', True),
            ])
            labels = [
                (self._normalize_match_text(synonym.name), synonym.company_id)
                for synonym in synonyms
                if synonym.company_id
            ]
        else:
            labels = [
                (self._normalize_match_text(company.name), company)
                for company in self.env['res.company'].sudo().search([])
            ]

        for norm, company in labels:
            if not norm or not company or norm_hint == norm:
                continue
            shorter, longer = (
                (norm_hint, norm) if len(norm_hint) <= len(norm) else (norm, norm_hint)
            )
            if len(shorter) >= 4 and shorter in longer:
                candidates |= company

        if len(candidates) == 1:
            return candidates
        return self.env['res.company']

    def _find_company_by_routing_hint(self, hint):
        """Match a company from an email/manual routing label (e.g. Destiny US).

        Order (full company match before synonyms):
        1. Exact ``res.company`` name
        2. Unique containment on company names
        3. Exact synonym name
        4. Unique containment on synonym names
        """
        company = self._find_company_by_exact_name(hint, include_synonyms=False)
        if company:
            return company
        company = self._company_unique_containment_match(hint, use_synonyms=False)
        if company:
            return company
        company = self._find_company_by_exact_synonym(hint)
        if company:
            return company
        return self._company_unique_containment_match(hint, use_synonyms=True)

    def _extract_email_company_hints(self):
        """Values after 'Empresa:' / 'Company:' in subject + email body."""
        email_text = self._get_mail_log_plaintext()
        hints = []
        seen = set()
        for pattern in COMPANY_ROUTING_HINT_PATTERNS:
            for match in re.finditer(pattern, email_text or '', flags=re.IGNORECASE):
                value = (match.group(1) or '').strip().splitlines()[0].strip(' .;,-')
                # Cut trailing noise after common separators on the same line.
                value = re.split(r'\s{2,}|\t|\|', value, maxsplit=1)[0].strip(' .;,-')
                key = self._normalize_match_text(value)
                if not key or key in seen or len(key) < 2:
                    continue
                seen.add(key)
                hints.append(value)
        return hints

    def _apply_company_match(self, parsed_data, company, field, field_label, document_value):
        parsed_data['_company_match'] = {
            'field': field,
            'field_label': field_label,
            'document_value': document_value or '',
            'odoo_value': company.display_name,
            'company_id': company.id,
            'company_name': company.display_name,
        }
        return company

    def _resolve_customer_company(self, parsed_data):
        """Resolve receiving company for the vendor bill.

        Priority (later steps only if earlier ones miss):
        1. Manual "Forzar empresa" on the mail log
        2. Email / Gemini routing label ("Empresa: Destiny US") — overrides PDF/XML
        3. Document NIT, then exact receiver name (existing behavior)

        Portal uploads tied to a PO still use document matching unless force /
        email routing is set; PO company is validated afterwards.
        """
        parsed_data = parsed_data or {}

        force_company = self.mail_log.force_company_id
        if force_company:
            return self._apply_company_match(
                parsed_data,
                force_company,
                'force_company',
                _('Forced company'),
                force_company.display_name,
            )

        # Prefer explicit email routing over the document receiver (Destiny CO
        # on the PDF vs "Empresa: Destiny US" in the mail body).
        email_hints = self._extract_email_company_hints()
        gemini_hint = (
            parsed_data.get('routing_company')
            or parsed_data.get('empresa_destino_correo')
            or ''
        ).strip()
        if gemini_hint:
            email_hints = [gemini_hint] + [
                hint for hint in email_hints
                if self._normalize_match_text(hint) != self._normalize_match_text(gemini_hint)
            ]
        for hint in email_hints:
            company = self._find_company_by_routing_hint(hint)
            if company:
                return self._apply_company_match(
                    parsed_data,
                    company,
                    'email_empresa',
                    _('Email "Empresa:" routing'),
                    hint,
                )

        vat = parsed_data.get('customer_vat') or ''
        name = parsed_data.get('customer_name') or ''
        company = self._find_company_by_vat(vat)
        if company:
            return self._apply_company_match(
                parsed_data,
                company,
                'vat',
                _('NIT / Tax ID'),
                vat,
            )
        company = self._find_company_by_exact_name(name)
        if company:
            return self._apply_company_match(
                parsed_data,
                company,
                'name',
                _('Company name (exact)'),
                name,
            )
        parsed_data['_company_match'] = False
        return self.env['res.company']

    def _is_valid_attachment(self, attachment):
        name = (attachment.name or '').strip().lower()
        if name.endswith(VALID_EXTENSIONS):
            return True
        mimetype = (attachment.mimetype or '').lower()
        return mimetype in VALID_MIMETYPES

    def _filename_image_mime(self, filename):
        name = (filename or '').strip().lower()
        for ext, mime in IMAGE_MIME_BY_EXT.items():
            if name.endswith(ext):
                return mime
        return ''

    def _is_image_attachment(self, attachment):
        mime = self._filename_image_mime(attachment.name)
        if mime:
            return True
        return (attachment.mimetype or '').lower() in VALID_IMAGE_MIMETYPES

    def _attachment_size_bytes(self, attachment):
        if not attachment.datas:
            return 0
        try:
            return len(base64.b64decode(attachment.datas))
        except (TypeError, ValueError):
            return 0

    def _is_signature_like_image(self, attachment):
        """Inline logos / Outlook image001.png should not go to Gemini."""
        basename = (attachment.name or '').strip().lower().rsplit('/', 1)[-1]
        if SIGNATURE_IMAGE_NAME_RE.search(basename):
            return True
        return self._attachment_size_bytes(attachment) < MIN_GEMINI_IMAGE_BYTES

    def _is_gemini_image_attachment(self, attachment):
        return (
            self._is_image_attachment(attachment)
            and bool(attachment.datas)
            and not self._is_signature_like_image(attachment)
        )

    def _filename_text_mime(self, filename):
        name = (filename or '').strip().lower()
        for ext, mime in TEXT_MIME_BY_EXT.items():
            if name.endswith(ext):
                return mime
        return ''

    def _is_text_document_attachment(self, attachment):
        """TXT / Word documents that Gemini will read as extracted text."""
        if self._filename_text_mime(attachment.name):
            return bool(attachment.datas)
        return (attachment.mimetype or '').lower() in VALID_TEXT_MIMETYPES and bool(
            attachment.datas
        )

    def _extract_text_from_docx_bytes(self, file_bytes):
        """Read plain text from a .docx (OOXML) without external deps."""
        try:
            with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
                xml_bytes = zf.read('word/document.xml')
        except (KeyError, zipfile.BadZipFile):
            return ''
        try:
            root = etree.fromstring(xml_bytes)
        except etree.XMLSyntaxError:
            return ''
        texts = root.xpath(
            '//*[local-name()="t"]/text()',
        )
        return '\n'.join(t.strip() for t in texts if (t or '').strip())

    def _extract_text_from_attachment(self, attachment):
        """Return UTF-8 text from txt/docx/doc for Gemini text parts."""
        if not attachment or not attachment.datas:
            return ''
        raw = base64.b64decode(attachment.datas)
        name = (attachment.name or '').strip().lower()
        if name.endswith('.txt') or (attachment.mimetype or '').lower() == 'text/plain':
            for encoding in ('utf-8', 'latin-1', 'cp1252'):
                try:
                    return raw.decode(encoding)
                except UnicodeDecodeError:
                    continue
            return raw.decode('utf-8', errors='ignore')
        if name.endswith('.docx') or 'wordprocessingml' in (
            attachment.mimetype or ''
        ).lower():
            return self._extract_text_from_docx_bytes(raw)
        if name.endswith('.doc') or (attachment.mimetype or '').lower() == (
            'application/msword'
        ):
            # Legacy .doc: best-effort ASCII/Latin extract (no OLE parser).
            text = raw.decode('latin-1', errors='ignore')
            cleaned = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]+', ' ', text)
            cleaned = re.sub(r'\s+', ' ', cleaned).strip()
            return cleaned if len(cleaned) >= 40 else ''
        return ''

    def _gemini_media_mime_type(self, attachment):
        if self._is_pdf_attachment(attachment):
            return 'application/pdf'
        mime = self._filename_image_mime(attachment.name)
        if mime:
            return mime
        mimetype = (attachment.mimetype or '').lower()
        if mimetype in VALID_IMAGE_MIMETYPES:
            return mimetype
        return 'application/pdf'

    def _get_valid_attachments(self):
        self.mail_log._sync_attachments_from_mail()
        attachments = self.mail_log.attachment_ids
        return attachments.filtered(self._is_valid_attachment)

    def _is_zip_attachment(self, attachment):
        name = (attachment.name or '').lower()
        mimetype = (attachment.mimetype or '').lower()
        return name.endswith('.zip') or mimetype in (
            'application/zip',
            'application/x-zip-compressed',
        )

    def _filter_zip_attachments(self, attachments):
        return attachments.filtered(self._is_zip_attachment)

    def _extract_xml_from_loose_attachments(self, attachments):
        xml_attachments = attachments.filtered(
            lambda att: att.name and att.name.lower().endswith('.xml')
        )
        if xml_attachments:
            return base64.b64decode(xml_attachments[0].datas)
        return None

    def _extract_xml_from_zip_attachments(self, attachments):
        for zatt in self._filter_zip_attachments(attachments):
            if not zatt.datas:
                continue
            raw = base64.b64decode(zatt.datas)
            try:
                with zipfile.ZipFile(BytesIO(raw)) as zf:
                    for name in zf.namelist():
                        if name.endswith('/') or '__macosx' in name.lower():
                            continue
                        if name.lower().endswith('.xml'):
                            return zf.read(name)
            except zipfile.BadZipFile:
                _logger.warning(
                    'Invalid ZIP attachment %s on mail log %s',
                    zatt.name, self.mail_log.id,
                )
        return None

    def _extract_xml_from_attachments(self, attachments):
        return (
            self._extract_xml_from_loose_attachments(attachments)
            or self._extract_xml_from_zip_attachments(attachments)
        )

    def _is_social_security_support_attachment(self, attachment):
        """Portal social-security supports must not feed Gemini / XML intake."""
        blob = '%s %s' % (
            attachment.description or '',
            attachment.name or '',
        )
        norm = self._normalize_match_text(blob)
        return (
            'social security' in norm
            or 'seguridad social' in norm
            or 'soporte de seguridad social' in norm
        )

    def _gemini_source_type_rank(self, attachment):
        """Secondary rank after filename: PDF > image > Word/TXT."""
        if self._is_pdf_attachment(attachment):
            return 3
        if self._is_gemini_image_attachment(attachment):
            return 2
        if self._is_text_document_attachment(attachment):
            return 1
        return 0

    def _gemini_source_kind(self, attachment):
        if self._is_pdf_attachment(attachment):
            return 'pdf'
        if self._is_gemini_image_attachment(attachment):
            return 'image'
        if self._is_text_document_attachment(attachment):
            return 'text'
        return False

    def _collect_gemini_source_candidates(self, attachments, zip_visuals=None):
        """PDF / image / Word-TXT candidates, excluding social-security supports."""
        zip_visuals = zip_visuals if zip_visuals is not None else self.env['ir.attachment']
        candidates = self.env['ir.attachment']
        candidates |= zip_visuals.filtered(
            lambda att: (
                self._is_pdf_attachment(att)
                or self._is_gemini_image_attachment(att)
            )
        )
        candidates |= attachments.filtered(self._is_pdf_attachment)
        candidates |= attachments.filtered(self._is_gemini_image_attachment)
        candidates |= attachments.filtered(self._is_text_document_attachment)
        return candidates.filtered(
            lambda att: not self._is_social_security_support_attachment(att)
        )

    def _intake_origin_for_attachment(self, attachment, zip_visuals=None):
        zip_visuals = zip_visuals if zip_visuals is not None else self.env['ir.attachment']
        kind = self._gemini_source_kind(attachment)
        if attachment in zip_visuals:
            return 'zip_pdf' if kind == 'pdf' else 'zip_image'
        if kind == 'pdf':
            return 'loose_pdf'
        if kind == 'image':
            return 'loose_image'
        if kind == 'text':
            return 'loose_text'
        return False

    def _resolve_document_intake(self, attachments, zip_pdfs=None, zip_visuals=None):
        """Choose the document to parse / send to Gemini.

        Filename priority wins over file type (PDF vs DOCX vs image).
        Social-security supports are never used as the billing source.
        XML is used only when no preferred Gemini candidate exists, or when
        the preferred file has no keyword score and an XML is available
        (typical DIAN mail with a generic representation PDF).
        """
        zip_visuals = zip_visuals if zip_visuals is not None else self.env['ir.attachment']
        if zip_pdfs:
            zip_visuals |= zip_pdfs
        empty = self.env['ir.attachment']

        candidates = self._collect_gemini_source_candidates(
            attachments, zip_visuals=zip_visuals,
        )
        preferred = self._select_preferred_document_attachment(candidates)
        preferred_score = (
            self._score_document_filename(preferred.name) if preferred else 0
        )

        zip_xml = (
            self._extract_xml_from_zip_attachments(attachments)
            if self._filter_zip_attachments(attachments) else None
        )
        loose_xml = self._extract_xml_from_loose_attachments(attachments)
        xml_content = zip_xml or loose_xml
        xml_origin = 'zip_xml' if zip_xml else ('loose_xml' if loose_xml else False)

        if preferred and (preferred_score > 0 or not xml_content):
            kind = self._gemini_source_kind(preferred)
            return {
                'kind': kind,
                'pdf': preferred,
                'xml_content': None,
                'origin': self._intake_origin_for_attachment(
                    preferred, zip_visuals=zip_visuals,
                ),
            }
        if xml_content:
            return {
                'kind': 'xml',
                'pdf': empty,
                'xml_content': xml_content,
                'origin': xml_origin,
            }
        if preferred:
            kind = self._gemini_source_kind(preferred)
            return {
                'kind': kind,
                'pdf': preferred,
                'xml_content': None,
                'origin': self._intake_origin_for_attachment(
                    preferred, zip_visuals=zip_visuals,
                ),
            }
        return {
            'kind': False,
            'pdf': empty,
            'xml_content': None,
            'origin': False,
        }

    def _list_zip_contents(self, attachments):
        """Return {zip_attachment_name: [member names]} for audit/debug."""
        result = {}
        zip_attachments = self._filter_zip_attachments(attachments)
        for zatt in zip_attachments:
            if not zatt.datas:
                result[zatt.name or _('ZIP')] = [_('(empty attachment)')]
                continue
            try:
                raw = base64.b64decode(zatt.datas)
                with zipfile.ZipFile(BytesIO(raw)) as zf:
                    result[zatt.name or _('ZIP')] = [
                        name for name in zf.namelist()
                        if not name.endswith('/') and '__macosx' not in name.lower()
                    ] or [_('(no files)')]
            except zipfile.BadZipFile:
                result[zatt.name or _('ZIP')] = [_('(invalid ZIP)')]
            except Exception as exc:
                result[zatt.name or _('ZIP')] = [_('Error: %s') % exc]
        return result

    def _extract_pdfs_from_zip_attachments(self, attachments, post_chatter=True):
        """Unzip PDF and image files from .zip attachments for Gemini evaluation."""
        zip_attachments = self._filter_zip_attachments(attachments)
        if not zip_attachments:
            return self.env['ir.attachment']

        zip_contents = self._list_zip_contents(attachments)
        existing_names = {
            (att.name or '').strip().lower()
            for att in self.mail_log.attachment_ids | attachments
        }
        existing_basenames = set()
        for name in existing_names:
            existing_basenames.add(name)
            if ' (from ' in name:
                existing_basenames.add(name.split(' (from ', 1)[0])

        created = self.env['ir.attachment']
        Attachment = self.env['ir.attachment'].sudo()

        for zatt in zip_attachments:
            if not zatt.datas:
                continue
            try:
                raw = base64.b64decode(zatt.datas)
                with zipfile.ZipFile(BytesIO(raw)) as zf:
                    for name in zf.namelist():
                        if name.endswith('/') or '__macosx' in name.lower():
                            continue
                        lower = name.lower()
                        image_mime = self._filename_image_mime(lower)
                        text_mime = self._filename_text_mime(lower)
                        if (
                            not lower.endswith('.pdf')
                            and not image_mime
                            and not text_mime
                        ):
                            continue
                        basename = name.rsplit('/', 1)[-1].strip()
                        if not basename:
                            continue
                        key = basename.lower()
                        if key in existing_basenames:
                            continue
                        file_bytes = zf.read(name)
                        if not file_bytes:
                            continue
                        display_name = basename
                        attachment = Attachment.create({
                            'name': display_name,
                            'type': 'binary',
                            'datas': base64.b64encode(file_bytes),
                            'mimetype': (
                                image_mime or text_mime or 'application/pdf'
                            ),
                            'description': _('Extracted from ZIP: %s') % (
                                zatt.name or 'ZIP',
                            ),
                            'res_model': self.mail_log._name,
                            'res_id': self.mail_log.id,
                        })
                        created |= attachment
                        existing_basenames.add(key)
                        existing_basenames.add(display_name.lower())
            except zipfile.BadZipFile:
                _logger.warning(
                    'Invalid ZIP attachment %s on mail log %s',
                    zatt.name, self.mail_log.id,
                )
            except Exception:
                _logger.exception(
                    'Error extracting files from ZIP %s on mail log %s',
                    zatt.name, self.mail_log.id,
                )

        if created:
            self.mail_log.write({
                'attachment_ids': [(4, att.id) for att in created],
            })
            _logger.info(
                'Extracted %s file(s) from ZIP on mail log %s: %s',
                len(created),
                self.mail_log.id,
                ', '.join(created.mapped('name')),
            )

        if post_chatter and zip_contents:
            content_lines = []
            for zip_name, members in zip_contents.items():
                content_lines.append(
                    '<li><b>%s</b>: %s</li>' % (
                        zip_name,
                        ', '.join(members),
                    )
                )
            if created:
                body = _(
                    'ZIP processed: extracted <b>%(count)s</b> document(s) for audit/'
                    'evaluation: %(files)s.'
                    '<br/>Source ZIP contents:<ul>%(contents)s</ul>'
                ) % {
                    'count': len(created),
                    'files': ', '.join(created.mapped('name')),
                    'contents': ''.join(content_lines),
                }
            else:
                body = _(
                    'ZIP inspected but <b>no PDF or image</b> was found to extract.'
                    '<br/>ZIP contents:<ul>%(contents)s</ul>'
                ) % {'contents': ''.join(content_lines)}
            self.mail_log.message_post(
                body=body,
                attachment_ids=created.ids,
                subtype_xmlid='mail.mt_note',
            )
        return created

    def _is_pdf_attachment(self, attachment):
        name = (attachment.name or '').strip().lower()
        mimetype = (attachment.mimetype or '').lower()
        return name.endswith('.pdf') or mimetype == 'application/pdf'

    def _get_document_filename_priority_rules(self):
        """Configurable filename keywords from Settings / Configuration menu."""
        Priority = self.env['bo.supplier.automation.document.name.priority']
        records = Priority.get_active_priorities()
        rules = []
        for record in records:
            keyword = self._normalize_match_text(record.name)
            if not keyword:
                continue
            rules.append({
                'keyword': keyword,
                'priority': record.priority or 0,
                'match_mode': record.match_mode or 'contains',
                'label': record.name,
            })
        if rules:
            return rules
        return [
            {
                'keyword': self._normalize_match_text(keyword),
                'priority': priority,
                'match_mode': match_mode,
                'label': keyword,
            }
            for keyword, priority, match_mode in DOCUMENT_FILENAME_KEYWORDS_FALLBACK
        ]

    def _filename_matches_priority_rule(self, bare_name, compact_name, rule):
        keyword = rule['keyword']
        if not keyword:
            return False
        if rule['match_mode'] == 'whole_word':
            pattern = re.compile(
                r'(?<![a-z0-9])%s(?![a-z0-9])' % re.escape(keyword),
            )
            return bool(pattern.search(bare_name))
        if rule['match_mode'] == 'starts_with':
            compact_keyword = re.sub(r'[\s_\-]+', '', keyword)
            return bare_name.startswith(keyword) or (
                bool(compact_keyword) and compact_name.startswith(compact_keyword)
            )
        if ' ' in keyword:
            return keyword in bare_name
        compact_keyword = re.sub(r'[\s_\-]+', '', keyword)
        return keyword in bare_name or (
            compact_keyword and compact_keyword in compact_name
        )

    def _looks_like_cuenta_cobro_ref(self, value):
        """True when document number/ref starts with CC (cuenta de cobro abbr).

        Matches CC-001, CC 123, CC123, CC/45. Bare "CC" alone is ignored to
        avoid confusing with a cédula label without a number.
        """
        text = (value or '').strip().upper()
        if not text:
            return False
        return bool(re.match(r'^CC([\s\-_/]?\d|\-)', text))

    def _score_document_filename(self, name):
        """Score attachment names using configured document filename priorities."""
        norm = self._normalize_match_text(name or '')
        if not norm:
            return 0
        bare = re.sub(r'\.(pdf|png|jpe?g|gif|webp|heic|heif)$', '', norm)
        compact = re.sub(r'[\s_\-]+', '', bare)
        score = 0
        for rule in self._get_document_filename_priority_rules():
            if self._filename_matches_priority_rule(bare, compact, rule):
                score = max(score, rule['priority'])
        return score

    def _select_preferred_document_attachment(self, attachments):
        """Prefer filenames with configured keywords, then file type, then size."""
        attachments = attachments.exists().filtered(
            lambda att: not self._is_social_security_support_attachment(att)
        )
        if not attachments:
            return self.env['ir.attachment']
        if len(attachments) == 1:
            return attachments[0]

        ranked = []
        for attachment in attachments:
            score = self._score_document_filename(attachment.name)
            type_rank = self._gemini_source_type_rank(attachment)
            size = self._attachment_size_bytes(attachment)
            ranked.append((score, type_rank, size, attachment.id, attachment))
        ranked.sort(
            key=lambda item: (item[0], item[1], item[2], item[3]),
            reverse=True,
        )
        preferred = ranked[0][4]
        if ranked[0][0] > 0:
            others = ', '.join(
                att.name
                for _score, _type, _size, _aid, att in ranked[1:]
                if att.name
            )
            labels = ', '.join(
                rule['label']
                for rule in self._get_document_filename_priority_rules()
                if rule.get('label')
            )
            if others:
                self.mail_log.message_post(
                    body=_(
                        'Several documents found. Preferring <b>%(chosen)s</b> '
                        'by configured filename priorities'
                        '%(labels)s. Other file(s): %(others)s'
                    ) % {
                        'chosen': preferred.name,
                        'labels': (' (%s)' % labels) if labels else '',
                        'others': others,
                    },
                    subtype_xmlid='mail.mt_note',
                )
        return preferred

    def _get_pdf_attachments(self, attachments):
        pdfs = attachments.filtered(self._is_pdf_attachment)
        extracted = self._extract_pdfs_from_zip_attachments(
            attachments, post_chatter=False,
        )
        pdfs |= extracted.filtered(self._is_pdf_attachment)
        return pdfs

    def _get_source_document_attachments(self, attachments):
        """PDF/image/ZIP from the email that should be stored on the vendor bill."""
        return attachments.filtered(
            lambda att: (
                self._is_pdf_attachment(att)
                or self._is_image_attachment(att)
                or (att.name or '').strip().lower().endswith('.zip')
                or (att.mimetype or '').lower() in (
                    'application/zip',
                    'application/x-zip-compressed',
                )
            )
        )

    def _pick_source_documents_for_move(self, attachments, preferred_document=None):
        """Return every valid email/portal attachment to copy onto the bill.

        Includes PDFs, images, XML, ZIP, Word/TXT and social-security supports.
        ``preferred_document`` is kept for API compatibility but no longer
        filters out sibling files from the same mail.
        """
        del preferred_document  # unused: attach all valid files
        all_attachments = attachments | self.mail_log.attachment_ids
        return all_attachments.filtered(self._is_valid_attachment)

    def _attach_source_documents_to_move(
        self, move, attachments, preferred_document=None,
    ):
        """Copy all valid source documents from the email/portal onto the bill."""
        source_docs = self._pick_source_documents_for_move(
            attachments, preferred_document=preferred_document,
        )
        if not source_docs:
            return self.env['ir.attachment']

        copied = self.env['ir.attachment']
        for attachment in source_docs:
            copied |= attachment.copy({
                'res_model': 'account.move',
                'res_id': move.id,
                'description': attachment.description or False,
            })
        names = ', '.join(source_docs.mapped('name'))
        move.message_post(
            body=_(
                'All source document(s) from the supplier email/portal were '
                'attached: %(names)s.'
            ) % {'names': names},
            attachment_ids=copied.ids,
            subtype_xmlid='mail.mt_note',
        )
        return copied

    def _unwrap_ubl_document_xml(self, xml_content):
        """Return Invoice/CreditNote/DebitNote XML.

        DIAN ZIPs ship an AttachedDocument envelope; the real UBL lives in
        cac:Attachment/cbc:Description. Parsing the envelope yields empty NITs.
        """
        if not xml_content:
            return xml_content
        if isinstance(xml_content, str):
            xml_bytes = xml_content.encode('utf-8')
        else:
            xml_bytes = xml_content
        try:
            root = etree.fromstring(xml_bytes)
        except etree.XMLSyntaxError:
            return xml_content
        local_name = etree.QName(root).localname
        if local_name in ('Invoice', 'CreditNote', 'DebitNote'):
            return xml_bytes
        descriptions = root.xpath(
            '//cac:Attachment//cbc:Description/text()',
            namespaces=UBL_NS,
        )
        markers = ('<Invoice', '<CreditNote', '<DebitNote')
        for desc in descriptions:
            text = (desc or '').strip()
            if not text or not any(marker in text for marker in markers):
                continue
            inner = text.encode('utf-8')
            try:
                inner_root = etree.fromstring(inner)
            except etree.XMLSyntaxError:
                continue
            if etree.QName(inner_root).localname in (
                'Invoice', 'CreditNote', 'DebitNote',
            ):
                return inner
        for node in root.xpath(
            '//*[local-name()="Invoice" or local-name()="CreditNote"'
            ' or local-name()="DebitNote"]'
        ):
            if node is root:
                continue
            return etree.tostring(node, encoding='utf-8')
        return xml_bytes

    def _fill_empty_header_from_xml(self, parsed_data, xml_parsed):
        """Copy identity fields from UBL when Gemini left them empty."""
        for key in (
            'customer_vat',
            'customer_name',
            'supplier_vat',
            'supplier_name',
            'invoice_ref',
            'invoice_date',
            'cufe',
            'purchase_order',
            'currency_code',
            'invoice_type_code',
            'operation_origin',
            'supplier_country',
        ):
            if not parsed_data.get(key) and xml_parsed.get(key):
                parsed_data[key] = xml_parsed[key]
        if not parsed_data.get('amount_total') and xml_parsed.get('amount_total'):
            parsed_data['amount_total'] = xml_parsed['amount_total']
        lines = parsed_data.get('lines') or []
        xml_lines = xml_parsed.get('lines') or []
        lines_empty = (
            not lines
            or all(not (line.get('name') or '').strip() for line in lines)
        )
        if lines_empty and xml_lines:
            parsed_data['lines'] = xml_lines
        return parsed_data

    def parse_xml_invoice(self, xml_content):
        xml_content = self._unwrap_ubl_document_xml(xml_content)
        try:
            root = etree.fromstring(xml_content)
        except etree.XMLSyntaxError as exc:
            raise UserError(_('Invalid XML structure: %s') % exc) from exc

        supplier_vat = ''
        customer_vat = ''
        supplier_name = ''
        customer_name = ''
        invoice_ref = ''
        invoice_date = False
        cufe = ''
        amount_total = 0.0

        supplier_nodes = root.xpath(
            '//cac:AccountingSupplierParty//cbc:CompanyID/text()',
            namespaces=UBL_NS,
        )
        customer_nodes = root.xpath(
            '//cac:AccountingCustomerParty//cbc:CompanyID/text()',
            namespaces=UBL_NS,
        )
        supplier_name_nodes = root.xpath(
            '//cac:AccountingSupplierParty//cbc:RegistrationName/text()'
            ' | //cac:AccountingSupplierParty//cac:PartyName/cbc:Name/text()',
            namespaces=UBL_NS,
        )
        customer_name_nodes = root.xpath(
            '//cac:AccountingCustomerParty//cbc:RegistrationName/text()'
            ' | //cac:AccountingCustomerParty//cac:PartyName/cbc:Name/text()',
            namespaces=UBL_NS,
        )
        ref_nodes = root.xpath('./cbc:ID/text()', namespaces=UBL_NS) or root.xpath(
            '//cbc:ID/text()', namespaces=UBL_NS,
        )
        date_nodes = root.xpath('./cbc:IssueDate/text()', namespaces=UBL_NS) or root.xpath(
            '//cbc:IssueDate/text()', namespaces=UBL_NS,
        )
        cufe_nodes = root.xpath(
            '//*[local-name()="UUID"]/text() | //cbc:UUID/text()',
            namespaces=UBL_NS,
        )
        total_nodes = root.xpath(
            '//cac:LegalMonetaryTotal/cbc:PayableAmount/text()',
            namespaces=UBL_NS,
        )
        order_ref_nodes = root.xpath(
            '//cac:OrderReference/cbc:ID/text()',
            namespaces=UBL_NS,
        )
        currency_nodes = root.xpath(
            './cbc:DocumentCurrencyCode/text() | //cbc:DocumentCurrencyCode/text()',
            namespaces=UBL_NS,
        )
        type_code_nodes = root.xpath(
            './cbc:InvoiceTypeCode/text() | //cbc:InvoiceTypeCode/text()',
            namespaces=UBL_NS,
        )
        supplier_country_nodes = root.xpath(
            '//cac:AccountingSupplierParty//cac:Country/cbc:IdentificationCode/text()',
            namespaces=UBL_NS,
        )

        if supplier_nodes:
            supplier_vat = supplier_nodes[0]
        if customer_nodes:
            customer_vat = customer_nodes[0]
        if supplier_name_nodes:
            supplier_name = supplier_name_nodes[0]
        if customer_name_nodes:
            customer_name = customer_name_nodes[0]
        if ref_nodes:
            invoice_ref = ref_nodes[0]
        if date_nodes:
            invoice_date = date_nodes[0]
        if cufe_nodes:
            cufe = cufe_nodes[0]
        if total_nodes:
            try:
                amount_total = float(total_nodes[0])
            except (TypeError, ValueError):
                amount_total = 0.0
        purchase_order_name = ''
        if order_ref_nodes:
            purchase_order_name = (order_ref_nodes[0] or '').strip()
        currency_code = (currency_nodes[0] or '').strip().upper() if currency_nodes else ''
        invoice_type_code = (type_code_nodes[0] or '').strip() if type_code_nodes else ''
        supplier_country = (
            (supplier_country_nodes[0] or '').strip().upper()
            if supplier_country_nodes else ''
        )
        operation_origin = (
            'exterior' if supplier_country and supplier_country != 'CO' else 'colombia'
        )

        raw_lines = self._parse_xml_invoice_lines(root)
        parsed_data = {
            'supplier_vat': supplier_vat,
            'customer_vat': customer_vat,
            'supplier_name': supplier_name,
            'customer_name': customer_name,
            'invoice_ref': invoice_ref,
            'invoice_date': invoice_date,
            'cufe': cufe,
            'amount_total': amount_total,
            'purchase_order': purchase_order_name,
            'lines': normalize_invoice_lines(raw_lines, amount_total=amount_total),
            'document_type': 'xml',
            'document_kind': 'invoice',
            'document_kind_label': 'factura',
            'currency_code': currency_code,
            'invoice_type_code': invoice_type_code,
            'supplier_country': supplier_country,
            'operation_origin': operation_origin,
            'has_cufe': bool(cufe),
        }
        self._classify_document_kind(parsed_data)
        return parsed_data

    def _parse_xml_invoice_lines(self, root):
        """Extract InvoiceLine detail from UBL XML."""
        lines = []
        invoice_lines = root.xpath('//cac:InvoiceLine', namespaces=UBL_NS)
        for line in invoice_lines:
            desc_nodes = line.xpath(
                './cac:Item/cbc:Description/text()',
                namespaces=UBL_NS,
            )
            name_nodes = line.xpath(
                './cac:Item/cbc:Name/text()',
                namespaces=UBL_NS,
            )
            code_nodes = line.xpath(
                './cac:Item/cac:SellersItemIdentification/cbc:ID/text()'
                ' | ./cac:Item/cac:BuyersItemIdentification/cbc:ID/text()'
                ' | ./cac:Item/cac:StandardItemIdentification/cbc:ID/text()',
                namespaces=UBL_NS,
            )
            qty_nodes = line.xpath(
                './cbc:InvoicedQuantity/text()',
                namespaces=UBL_NS,
            )
            price_nodes = line.xpath(
                './cac:Price/cbc:PriceAmount/text()',
                namespaces=UBL_NS,
            )
            subtotal_nodes = line.xpath(
                './cbc:LineExtensionAmount/text()',
                namespaces=UBL_NS,
            )
            name = (desc_nodes or name_nodes or [''])[0]
            code = (code_nodes or [''])[0]
            try:
                quantity = float(qty_nodes[0]) if qty_nodes else 1.0
            except (TypeError, ValueError):
                quantity = 1.0
            try:
                price_unit = float(price_nodes[0]) if price_nodes else 0.0
            except (TypeError, ValueError):
                price_unit = 0.0
            try:
                subtotal = float(subtotal_nodes[0]) if subtotal_nodes else 0.0
            except (TypeError, ValueError):
                subtotal = 0.0
            if not name and not code:
                continue
            tax_requests = self._parse_xml_line_taxes(line)
            lines.append({
                'descripcion': name,
                'codigo': code,
                'cantidad': quantity or 1.0,
                'precio_unitario': price_unit,
                'subtotal': subtotal,
                'impuestos': tax_requests,
            })
        return lines

    def _parse_xml_line_taxes(self, line):
        requests = []
        subtotals = line.xpath('./cac:TaxTotal/cac:TaxSubtotal', namespaces=UBL_NS)
        for subtotal in subtotals:
            names = subtotal.xpath(
                './/cac:TaxScheme/cbc:Name/text() | .//cac:TaxScheme/cbc:ID/text()',
                namespaces=UBL_NS,
            )
            percents = subtotal.xpath('.//cbc:Percent/text()', namespaces=UBL_NS)
            name = (names or [''])[0]
            amount = None
            if percents:
                try:
                    amount = float(percents[0])
                except (TypeError, ValueError):
                    amount = None
            if name or amount is not None:
                requests.append({
                    'nombre': name,
                    'porcentaje': amount,
                })
        return requests

    def _get_purchase_tax_catalog(self, companies=None):
        domain = [
            ('type_tax_use', '=', 'purchase'),
            ('active', '=', True),
        ]
        if companies:
            domain.append(('company_id', 'in', companies.ids))
        taxes = self.env['account.tax'].sudo().search(domain)
        catalog = []
        for tax in taxes:
            catalog.append({
                'id': tax.id,
                'name': tax.name,
                'amount': tax.amount,
                'amount_type': tax.amount_type,
                'company': tax.company_id.display_name,
                'company_id': tax.company_id.id,
                'tax_group': tax.tax_group_id.name if tax.tax_group_id else '',
                'country': (
                    tax.country_id.code
                    or tax.company_id.country_id.code
                    or ''
                ),
                'description': tax.description or '',
            })
        return taxes, catalog

    def _tax_prompt_context(self, company=None, parsed_data=None, partner=None):
        companies = company or self.env['res.company'].sudo().search([])
        if company and len(company) == 1:
            companies = company
        _taxes, catalog = self._get_purchase_tax_catalog(companies)
        parsed_data = parsed_data or {}
        partner = partner or self.env['res.partner']
        if is_require_matched_taxes(self.env):
            missing_policy = (
                'Si impuestos_completos=false, declara impuestos_faltantes con detalle. '
                'POLÍTICA ACTIVA: Odoo NO creará la factura hasta que existan todos '
                'los impuestos de compra exigibles en el catálogo de la compañía receptora.'
            )
        else:
            missing_policy = (
                'Si impuestos_completos=false, declara impuestos_faltantes. '
                'La factura se creará igual; Odoo dejará advertencia en analisis_fiscal '
                'y marcará revisión manual.'
            )
        return {
            'company_name': company.name if company and len(company) == 1 else ', '.join(companies.mapped('name')),
            'company_country': (
                company.country_id.code if company and len(company) == 1 else ''
            ) or 'CO',
            'company_vat': company.vat if company and len(company) == 1 else '',
            'supplier_name': (
                parsed_data.get('supplier_name')
                or (partner.name if partner else '')
            ),
            'supplier_country': partner.country_id.code if partner else '',
            'supplier_vat': parsed_data.get('supplier_vat') or (partner.vat if partner else ''),
            'document_kind': parsed_data.get('document_kind') or '',
            'tax_catalog': format_tax_catalog_text(catalog),
            'currencies': self._active_currency_codes_text(),
            'uvt_amount': self._get_uvt_amount(),
            'supplier_city': self._partner_city(partner) or parsed_data.get('service_city') or '',
            'supplier_person_type': (
                parsed_data.get('supplier_person_type')
                or self._partner_person_type(partner)
            ),
            'missing_taxes_policy': missing_policy,
        }

    def _get_mail_log_plaintext(self):
        """Subject + email/chatter bodies for cost-center hints."""
        parts = [self.mail_log.name or '']
        Message = self.env['mail.message'].sudo()
        messages = Message.search([
            ('model', '=', self.mail_log._name),
            ('res_id', '=', self.mail_log.id),
            ('message_type', 'in', ('email', 'comment')),
        ], order='id asc', limit=8)
        for message in messages:
            text = html2plaintext(message.body or '').strip()
            if text:
                parts.append(text)
        return '\n'.join(part for part in parts if part).strip()

    def _is_colombian_company(self, company):
        """True when the company uses Colombian localization (country CO)."""
        return bool(
            company
            and company.country_id
            and (company.country_id.code or '').upper() == 'CO'
        )

    def _account_code_digits(self, code):
        """Numeric digits only from a PUC / account code."""
        return re.sub(r'[^0-9]', '', code or '')

    def _is_eight_digit_puc_code(self, code):
        """Colombian detail (imputable) PUC accounts are 8 numeric digits."""
        return len(self._account_code_digits(code)) == 8

    def _prompt_company(self):
        """Best company known before Gemini extraction (force / email / PO / env).

        Prefer forced company or "Empresa:" email routing so tax/PUC catalogs
        already match the company where the bill will be created.
        """
        if self.mail_log.force_company_id:
            return self.mail_log.force_company_id
        for hint in self._extract_email_company_hints():
            company = self._find_company_by_routing_hint(hint)
            if company:
                return company
        company = self.mail_log.company_id
        if not company and self.mail_log.purchase_order_id:
            company = self.mail_log.purchase_order_id.company_id
        return company or self.env.company

    def _get_expense_account_catalog(self, company):
        """Active expense/cost accounts of the company (PUC slice for Gemini).

        For Colombian companies only 8-digit (detail) codes are included so
        Gemini and matching post to imputable PUC accounts, not group levels.
        """
        Account = self.env['account.account'].sudo()
        domain = [
            ('account_type', 'in', list(EXPENSE_ACCOUNT_TYPES)),
        ]
        if 'company_id' in Account._fields:
            domain.append(('company_id', '=', company.id))
        elif 'company_ids' in Account._fields:
            domain.append(('company_ids', 'in', [company.id]))
        if 'deprecated' in Account._fields:
            domain.append(('deprecated', '=', False))
        # Fetch a wider slice first; CO filter may drop most rows.
        search_limit = 2500 if self._is_colombian_company(company) else 400
        accounts = Account.search(domain, order='code, name', limit=search_limit)
        if self._is_colombian_company(company):
            accounts = accounts.filtered(
                lambda rec: self._is_eight_digit_puc_code(rec.code),
            )[:500]
        catalog = []
        for account in accounts:
            catalog.append({
                'id': account.id,
                'code': account.code or '',
                'name': account.name or '',
                'account_type': account.account_type or '',
            })
        return accounts, catalog

    def _get_analytic_account_catalog(self, company):
        Analytic = self.env['account.analytic.account'].sudo()
        domain = [('active', '=', True)]
        if 'company_id' in Analytic._fields:
            domain += [
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id),
            ]
        analytics = Analytic.search(domain, order='code, name', limit=400)
        catalog = []
        for account in analytics:
            catalog.append({
                'id': account.id,
                'code': account.code or '',
                'name': account.name or '',
            })
        return analytics, catalog

    def _accounting_prompt_context(self, company=None):
        company = company or self._prompt_company()
        _accounts, account_catalog = self._get_expense_account_catalog(company)
        _analytics, analytic_catalog = self._get_analytic_account_catalog(company)
        is_co = self._is_colombian_company(company)
        if is_co:
            puc_rules = (
                'LOCALIZACIÓN COLOMBIA: el catálogo SOLO incluye cuentas PUC de '
                '8 dígitos (imputables). Debes devolver cuenta_codigo EXACTO de '
                '8 dígitos del catálogo. NUNCA uses códigos de 1-6 dígitos '
                '(agrupadores). Si ninguna cuenta de 8 dígitos aplica, deja '
                'cuenta_codigo y cuenta_nombre vacíos y llena cuenta_comentario '
                'explicando qué cuenta nueva debería crearse (código sugerido de '
                '8 dígitos + nombre + justificación); repítelo en analisis_fiscal.'
            )
        else:
            puc_rules = (
                'Usa SOLO cuentas del catálogo anexo. Preferir cuenta_codigo '
                'exacto. Si no hay match, deja cuenta_codigo/cuenta_nombre '
                'vacíos y explica en cuenta_comentario si hace falta crear una.'
            )
        return {
            'email_text': self._get_mail_log_plaintext(),
            'company_name': company.display_name if company else '',
            'company_country': (
                (company.country_id.code or '').upper() if company and company.country_id
                else ''
            ),
            'puc_rules': puc_rules,
            'account_catalog': format_account_catalog_text(account_catalog),
            'analytic_catalog': format_analytic_catalog_text(analytic_catalog),
        }

    def _product_expense_account(self, product, company):
        """Expense account configured on the product / category for the company."""
        if not product:
            return self.env['account.account']
        product = product.with_company(company)
        account = product.property_account_expense_id
        if not account and product.categ_id:
            account = product.categ_id.with_company(
                company,
            ).property_account_expense_categ_id
        return account.sudo() if account else self.env['account.account']

    def _format_missing_account_note(
        self, company, line_name=None, code=None, name=None, comment=None,
        match_reason=None,
    ):
        """Human note when no PUC account could be applied (for bill / AI reply)."""
        parts = []
        if self._is_colombian_company(company):
            parts.append(_(
                'No 8-digit Colombian PUC account matched for line "%(line)s".'
            ) % {'line': line_name or '-'})
        else:
            parts.append(_(
                'No expense/cost account matched for line "%(line)s".'
            ) % {'line': line_name or '-'})
        if code or name:
            parts.append(_(
                'AI suggestion: code=%(code)s name=%(name)s.'
            ) % {
                'code': code or '-',
                'name': name or '-',
            })
        if comment:
            parts.append(_('AI account comment: %s') % comment)
        elif self._is_colombian_company(company):
            parts.append(_(
                'Create a new 8-digit PUC expense/cost account if needed, '
                'then reprocess or assign it manually.'
            ))
        if match_reason:
            parts.append(match_reason)
        return ' '.join(parts)

    def _match_expense_account(
        self, company, code=None, name=None, product=None, line_name=None,
    ):
        """Resolve a company expense/cost account from PUC hints or product.

        Colombian companies only accept 8-digit (detail) PUC codes.
        """
        accounts, _catalog = self._get_expense_account_catalog(company)
        Account = self.env['account.account']
        is_co = self._is_colombian_company(company)
        code = (code or '').strip()
        name = (name or '').strip()
        if code:
            digits = self._account_code_digits(code)
            if is_co and digits and len(digits) != 8:
                # Prefer expanding a shorter PUC prefix to a unique 8-digit leaf.
                if len(digits) >= 4:
                    prefix = accounts.filtered(
                        lambda rec: self._account_code_digits(
                            rec.code,
                        ).startswith(digits),
                    )
                    if len(prefix) == 1:
                        return prefix, _(
                            'Matched by PUC prefix %(prefix)s → 8-digit %(code)s'
                        ) % {
                            'prefix': digits,
                            'code': prefix.code,
                        }
                # Do not accept non-8-digit exact codes for Colombia.
            else:
                exact = accounts.filtered(
                    lambda rec: (rec.code or '') == code
                    or self._account_code_digits(rec.code) == digits
                )
                if exact:
                    return exact[:1], _('Matched by PUC code %s') % code
                if not is_co and len(digits) >= 4:
                    prefix = accounts.filtered(
                        lambda rec: (rec.code or '').startswith(digits[:6])
                    )
                    if len(prefix) == 1:
                        return prefix, _(
                            'Matched by PUC code prefix %s'
                        ) % digits[:6]

        hint = name or line_name or ''
        if hint:
            best = Account
            best_score = 0.0
            for candidate in accounts:
                score = max(
                    self._token_overlap_score(hint, candidate.name or ''),
                    self._token_overlap_score(hint, candidate.display_name or ''),
                    self._product_name_match_score(hint, candidate.name or '') / 1000.0,
                )
                if score > best_score:
                    best = candidate
                    best_score = score
            threshold = 0.55 if is_co else 0.45
            if best and best_score >= threshold:
                return best, _(
                    'Matched expense account by name similarity '
                    '(%(score).0f%%): %(account)s'
                ) % {
                    'score': best_score * 100,
                    'account': best.display_name,
                }

        product_account = self._product_expense_account(product, company)
        if product_account:
            if is_co and not self._is_eight_digit_puc_code(product_account.code):
                return Account, _(
                    'Product expense account %(account)s is not an 8-digit '
                    'PUC code; skipped for Colombian localization.'
                ) % {'account': product_account.display_name}
            return product_account, _(
                'Using product expense account %s'
            ) % product_account.display_name
        return Account, ''

    def _extract_cost_center_hint(self, parsed_data=None):
        """Cost center text from Gemini and/or email body patterns."""
        parsed_data = parsed_data or {}
        hints = []
        for key in ('cost_center', 'centro_costos', 'analytic_account'):
            value = (parsed_data.get(key) or '').strip()
            if value:
                hints.append(value)
        email_text = self._get_mail_log_plaintext()
        for pattern in COST_CENTER_HINT_PATTERNS:
            for match in re.finditer(pattern, email_text or '', flags=re.IGNORECASE):
                value = (match.group(1) or '').strip().splitlines()[0].strip(' .;,-')
                if value:
                    hints.append(value)
        unique = []
        seen = set()
        for hint in hints:
            key = self._normalize_match_text(hint)
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append(hint)
        return unique

    def _extract_cost_center_id(self, parsed_data=None):
        """Numeric analytic account id suggested by Gemini (catalog id)."""
        parsed_data = parsed_data or {}
        raw = (
            parsed_data.get('cost_center_id')
            or parsed_data.get('centro_costos_id')
            or parsed_data.get('analytic_account_id')
        )
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return 0
        return value if value > 0 else 0

    def _analytic_exact_labels(self, account):
        """Normalized labels used for exact (case-insensitive) analytic match."""
        labels = []
        for raw in (account.name, account.code, account.display_name):
            norm = self._normalize_match_text(raw or '')
            if norm:
                labels.append(norm)
            code = self._normalize_match_code(raw or '')
            if code:
                labels.append(code)
        return labels

    def _match_analytic_exact(self, analytics, hint):
        """Full-name / code match ignoring case and accents; no fuzzy.

        Returns the unique analytic whose name, code or display_name equals the
        hint after normalization. If several share the same label, prefers the
        one whose `name` matches (over code/display_name).
        """
        Analytic = self.env['account.analytic.account']
        norm_hint = self._normalize_match_text(hint)
        hint_code = self._normalize_match_code(hint)
        if not norm_hint and not hint_code:
            return Analytic

        name_hits = Analytic
        other_hits = Analytic
        for candidate in analytics:
            name_norm = self._normalize_match_text(candidate.name or '')
            if norm_hint and name_norm and name_norm == norm_hint:
                name_hits |= candidate
                continue
            labels = self._analytic_exact_labels(candidate)
            if norm_hint and norm_hint in labels:
                other_hits |= candidate
            elif hint_code and hint_code in labels:
                other_hits |= candidate
        if len(name_hits) == 1:
            return name_hits
        if not name_hits and len(other_hits) == 1:
            return other_hits
        # Ambiguous exact labels → do not guess here; fuzzy may still apply.
        return Analytic

    def _analytic_label_match_score(self, hint, label):
        """Fuzzy score (0..1) for cost-center hints — used only after exact fails.

        Avoid loose substring hits on short tokens that always map to the same
        analytic account (e.g. 'costo' inside many names).
        """
        if not hint or not label:
            return 0.0
        norm_hint = self._normalize_match_text(hint)
        norm_label = self._normalize_match_text(label)
        if not norm_hint or not norm_label:
            return 0.0
        if norm_hint == norm_label:
            return 1.0
        shorter, longer = (
            (norm_hint, norm_label)
            if len(norm_hint) <= len(norm_label)
            else (norm_label, norm_hint)
        )
        # Containment only when the shorter text is meaningful and close in size.
        if (
            len(shorter) >= 8
            and len(shorter) >= max(8, int(0.7 * len(longer)))
            and shorter in longer
        ):
            return 0.85
        return max(
            self._token_overlap_score(hint, label),
            self._product_name_match_score(hint, label) / 1000.0,
        )

    def _match_analytic_account(self, company, hints, analytic_id=None):
        """Pick analytic / cost center for the company.

        Priority when there is no PO analytic (PO distribution always wins
        upstream in `_prepare_invoice_line_vals` / `_link_bill_to_purchase_order`):
        1. Exact full name or code (case/accent-insensitive)
        2. Gemini catalog id (only if no exact text match)
        3. Fuzzy similarity with a clear margin over the runner-up
        """
        Analytic = self.env['account.analytic.account']
        analytics, _catalog = self._get_analytic_account_catalog(company)
        if not analytics:
            return Analytic, ''

        # Longer / more specific email hints first (e.g. full CECO name).
        ordered_hints = sorted(
            [hint for hint in (hints or []) if (hint or '').strip()],
            key=lambda value: len(self._normalize_match_text(value)),
            reverse=True,
        )

        for hint in ordered_hints:
            exact = self._match_analytic_exact(analytics, hint)
            if exact:
                return exact, _(
                    'Cost center "%(hint)s" matched exactly to %(account)s'
                ) % {
                    'hint': hint,
                    'account': exact.display_name,
                }

        if analytic_id:
            by_id = analytics.filtered(lambda rec: rec.id == int(analytic_id))[:1]
            if by_id:
                return by_id, _(
                    'Cost center matched by catalog id %(id)s → %(account)s'
                ) % {
                    'id': analytic_id,
                    'account': by_id.display_name,
                }

        if not ordered_hints:
            return Analytic, ''

        best = Analytic
        best_score = 0.0
        second_score = 0.0
        best_hint = ''
        for hint in ordered_hints:
            for candidate in analytics:
                labels = [
                    candidate.name or '',
                    candidate.code or '',
                    candidate.display_name or '',
                ]
                score = 0.0
                for label in labels:
                    score = max(score, self._analytic_label_match_score(hint, label))
                if score > best_score:
                    second_score = best_score
                    best = candidate
                    best_score = score
                    best_hint = hint
                elif score > second_score:
                    second_score = score

        # Require a solid hit and a clear gap so similar names do not steal.
        if (
            best
            and best_score >= 0.70
            and (best_score - second_score) >= 0.08
        ):
            return best, _(
                'Cost center "%(hint)s" matched to %(account)s '
                '(%(score).0f%% similarity)'
            ) % {
                'hint': best_hint,
                'account': best.display_name,
                'score': best_score * 100,
            }
        return Analytic, ''

    def _analytic_distribution_for(self, analytic_account):
        if not analytic_account:
            return False
        return {str(analytic_account.id): 100}

    def _po_line_analytic_distribution(self, po_line):
        if not po_line or 'analytic_distribution' not in po_line._fields:
            return False
        return po_line.analytic_distribution or False

    def _po_lines_for_bill_link(self, purchase_order):
        """PO lines usable for bill linking (sections/notes excluded).

        Product is optional: cuentas de cobro often map AI lines to service
        lines that must still donate their analytic_distribution.
        """
        if not purchase_order:
            return self.env['purchase.order.line']
        return purchase_order.order_line.filtered(lambda line: not line.display_type)

    def _match_invoice_line_to_po_line(self, invoice_line, po_lines, used):
        """Match a bill line to a PO line for portal/AI support documents.

        Order: product → description (AI text vs PO name) → amount → sequential.
        """
        available = po_lines - used
        if not available:
            return self.env['purchase.order.line']

        if invoice_line.product_id:
            by_product = available.filtered(
                lambda line: line.product_id == invoice_line.product_id
            )[:1]
            if by_product:
                return by_product

        inv_name = invoice_line.name or ''
        best = self.env['purchase.order.line']
        best_score = 0
        for po_line in available:
            candidates = [po_line.name or '']
            if po_line.product_id:
                candidates.append(po_line.product_id.display_name or '')
                candidates.append(po_line.product_id.name or '')
            for candidate in candidates:
                if not candidate:
                    continue
                score = self._product_name_match_score(inv_name, candidate)
                score = max(
                    score,
                    int(self._token_overlap_score(inv_name, candidate) * 1000),
                )
                if score > best_score:
                    best_score = score
                    best = po_line
        # ~0.40 token overlap or solid ILIKE-style name hit.
        if best and best_score >= 400:
            return best

        inv_amount = abs(invoice_line.price_subtotal or (
            (invoice_line.quantity or 0.0) * (invoice_line.price_unit or 0.0)
        ))
        if inv_amount:
            closest = self.env['purchase.order.line']
            closest_delta = None
            for po_line in available:
                po_amount = abs(po_line.price_subtotal or (
                    (po_line.product_qty or 0.0) * (po_line.price_unit or 0.0)
                ))
                delta = abs(po_amount - inv_amount)
                if closest_delta is None or delta < closest_delta:
                    closest_delta = delta
                    closest = po_line
            # Accept when within 5% of the line amount (or 1 currency unit).
            if closest and closest_delta is not None:
                tolerance = max(inv_amount * 0.05, 1.0)
                if closest_delta <= tolerance:
                    return closest

        return available[:1]

    def _validate_invoice_accounts(self, move, company):
        """Accounting expert check: expense/cost accounts belong to the company."""
        notes = []
        for line in move.invoice_line_ids.filtered(lambda rec: not rec.display_type):
            account = line.account_id
            if not account:
                notes.append(_(
                    'Line "%(line)s" has no account; review PUC mapping.'
                ) % {'line': line.name or line.display_name})
                continue
            company_ok = True
            if 'company_id' in account._fields and account.company_id:
                company_ok = account.company_id == company
            elif 'company_ids' in account._fields and account.company_ids:
                company_ok = company in account.company_ids
            if not company_ok:
                notes.append(_(
                    'Account %(account)s on line "%(line)s" is not for company %(company)s.'
                ) % {
                    'account': account.display_name,
                    'line': line.name or '',
                    'company': company.display_name,
                })
            if (
                account.account_type
                and account.account_type not in EXPENSE_ACCOUNT_TYPES
                and not account.account_type.startswith('asset')
            ):
                notes.append(_(
                    'Account %(account)s (type %(type)s) on line "%(line)s" '
                    'does not look like an expense/cost PUC account.'
                ) % {
                    'account': account.display_name,
                    'type': account.account_type,
                    'line': line.name or '',
                })
            if (
                self._is_colombian_company(company)
                and not self._is_eight_digit_puc_code(account.code)
            ):
                notes.append(_(
                    'Account %(account)s on line "%(line)s" is not an 8-digit '
                    'PUC code required for Colombian localization.'
                ) % {
                    'account': account.display_name,
                    'line': line.name or '',
                })
        return notes

    def _tax_amounts_match(self, tax_amount, request_amount):
        """Compare tax rates; retenciones in Odoo are often negative (-20 vs 20)."""
        if request_amount in (None, ''):
            return False
        try:
            tax_val = float(tax_amount)
            req_val = float(request_amount)
        except (TypeError, ValueError):
            return False
        return tax_val == req_val or abs(tax_val) == abs(req_val)

    def _extract_tax_amount(self, request):
        amount = request.get('amount')
        if amount not in (None, ''):
            try:
                return float(amount)
            except (TypeError, ValueError):
                pass
        return self._extract_amount_from_tax_text(request.get('name') or '')

    def _extract_amount_from_tax_text(self, text):
        norm = self._normalize_match_text(text or '')
        match = re.search(r'(-?\d+(?:\.\d+)?)\s*(?:%|por ciento)', norm)
        if match:
            try:
                return float(match.group(1))
            except (TypeError, ValueError):
                return None
        match = re.search(r'(-?\d+(?:\.\d+)?)\s*$', norm)
        if match:
            try:
                return float(match.group(1))
            except (TypeError, ValueError):
                return None
        return None

    def _normalize_tax_synonyms(self, text):
        norm = self._normalize_match_text(text or '')
        replacements = (
            ('retencion en la fuente', 'retefuente'),
            ('retencion de la fuente', 'retefuente'),
            ('no residente', 'exterior'),
            ('art 408 et', '408'),
            ('art 408', '408'),
            ('pagos al exterior', 'exterior'),
            ('licenciamiento', 'exterior'),
            ('computacion en la nube', 'exterior'),
            ('servicios de computacion', 'exterior'),
            ('cloud', 'exterior'),
            ('saas', 'exterior'),
            ('reteica', 'ica'),
            ('arrendamiento', 'arrendamientos'),
        )
        for old, new in replacements:
            norm = norm.replace(old, new)
        return norm

    def _is_exterior_retention_request(self, request):
        tipo = (request.get('tipo') or '').lower()
        text = self._normalize_tax_synonyms(request.get('name') or '')
        if 'pagos al exterior' in text:
            return True
        if tipo not in ('no_residente', 'retencion_fuente', 'otro', ''):
            return False
        signals = (
            'exterior', '408', 'licenciamiento', 'nube', 'cloud', 'saas',
            'software', 'computacion', 'digital', 'hosting',
        )
        if not any(signal in text for signal in signals):
            return False
        amount = self._extract_tax_amount(request)
        if amount is None:
            return True
        return abs(float(amount)) in (20.0, 15.0, 10.0, 25.0, 33.0)

    def _match_exterior_retention_tax(self, taxes, request):
        if not self._is_exterior_retention_request(request):
            return self.env['account.tax']
        amount = self._extract_tax_amount(request)
        candidates = taxes.filtered(
            lambda rec: any(
                keyword in self._normalize_match_text(rec.name)
                for keyword in ('exterior', 'retefuente', '408')
            )
        )
        if amount is not None:
            narrowed = candidates.filtered(
                lambda rec: self._tax_amounts_match(rec.amount, amount)
            )
            if narrowed:
                candidates = narrowed
        preferred = candidates.filtered(
            lambda rec: 'pagos al exterior' in self._normalize_match_text(rec.name)
        )
        if len(preferred) == 1:
            return preferred
        if len(candidates) == 1:
            return candidates
        if preferred:
            return preferred[:1]
        return self.env['account.tax']

    def _token_overlap_score(self, left, right):
        left_tokens = set(re.findall(
            r'[a-z0-9]+',
            self._normalize_tax_synonyms(left),
        ))
        right_tokens = set(re.findall(
            r'[a-z0-9]+',
            self._normalize_tax_synonyms(right),
        ))
        stopwords = {'de', 'la', 'el', 'en', 'y', 'por', 'al', 'del', 'los', 'las'}
        left_tokens -= stopwords
        right_tokens -= stopwords
        if not left_tokens or not right_tokens:
            return 0.0
        intersection = left_tokens & right_tokens
        return len(intersection) / max(len(left_tokens), len(right_tokens))

    def _match_tax_requests(self, company, requests):
        """Map Gemini/XML tax requests to purchase taxes of the company."""
        taxes, _catalog = self._get_purchase_tax_catalog(company)
        matched = self.env['account.tax']
        unmatched = []
        for request in requests or []:
            tax = self.env['account.tax']
            if request.get('id'):
                candidate = taxes.filtered(lambda rec: rec.id == request['id'])
                if candidate:
                    tax = candidate[:1]
            if not tax and request.get('name'):
                norm = self._normalize_tax_synonyms(request['name'])
                for candidate in taxes:
                    if self._normalize_tax_synonyms(candidate.name) == norm:
                        tax = candidate
                        break
                if not tax:
                    for candidate in taxes:
                        if self._texts_match(
                            self._normalize_tax_synonyms(candidate.name),
                            norm,
                        ):
                            tax = candidate
                            break
                if not tax:
                    best_score = 0.0
                    best_tax = self.env['account.tax']
                    min_score = 0.35 if self._is_exterior_retention_request(request) else 0.55
                    for candidate in taxes:
                        score = self._token_overlap_score(request['name'], candidate.name)
                        if score > best_score and score >= min_score:
                            best_score = score
                            best_tax = candidate
                    if best_tax:
                        tax = best_tax
            if not tax:
                amount = self._extract_tax_amount(request)
                if amount is not None:
                    request = dict(request, amount=amount)
            if not tax and request.get('amount') is not None:
                amount_matches = taxes.filtered(
                    lambda rec: self._tax_amounts_match(
                        rec.amount, request['amount'],
                    )
                )
                if len(amount_matches) == 1:
                    tax = amount_matches
                elif len(amount_matches) > 1:
                    tipo = (request.get('tipo') or '').lower()
                    if tipo in ('retencion_fuente', 'no_residente', 'otro', ''):
                        exterior = amount_matches.filtered(
                            lambda rec: 'exterior' in self._normalize_match_text(rec.name)
                            or '408' in self._normalize_match_text(rec.name)
                            or 'retefuente' in self._normalize_match_text(rec.name)
                        )
                        if len(exterior) == 1:
                            tax = exterior
                        elif exterior:
                            tax = exterior[:1]
            if not tax:
                tax = self._match_exterior_retention_tax(taxes, request)
            if tax:
                matched |= tax
            else:
                unmatched.append(request)
        return matched, unmatched

    def _filter_missing_taxes_against_catalog(self, company, missing_taxes):
        """Drop Gemini false positives when the tax already exists in Odoo."""
        still_missing = []
        resolved = []
        for item in missing_taxes or []:
            matched, _unmatched = self._match_tax_requests(company, [{
                'id': False,
                'name': item.get('name'),
                'amount': item.get('amount'),
                'tipo': item.get('tipo'),
            }])
            if matched:
                resolved.append((item, matched))
            else:
                still_missing.append(item)
        return still_missing, resolved

    def _apply_resolved_taxes_to_lines(self, parsed_data, resolved_taxes):
        """Assign recovered Odoo taxes to lines that Gemini left without impuestos."""
        if not resolved_taxes:
            return
        lines = parsed_data.get('lines') or []
        if not lines:
            return
        tax_requests = []
        seen_ids = set()
        for _item, tax_recordset in resolved_taxes:
            for tax in tax_recordset:
                if tax.id in seen_ids:
                    continue
                seen_ids.add(tax.id)
                tax_requests.append({
                    'id': tax.id,
                    'name': tax.name,
                    'amount': tax.amount,
                })
        if not tax_requests:
            return
        for line in lines:
            if line.get('tax_requests'):
                continue
            line['tax_requests'] = list(tax_requests)

    def _merge_fiscal_analysis_with_missing_taxes(self, parsed_data, missing_taxes):
        advisory = format_missing_taxes_advisory(missing_taxes)
        analysis = (parsed_data.get('fiscal_analysis') or '').strip()
        if analysis and advisory not in analysis:
            return '%s\n\n%s' % (analysis, advisory)
        return advisory or analysis

    def _fail_missing_taxes(self, missing_taxes, analysis=''):
        return self._fail(
            'bo_supplier_automation.fail_reason_missing_taxes',
            format_missing_taxes_message(missing_taxes, analysis=analysis),
        )

    def _get_gemini_timeout(self):
        try:
            return max(30, int(self._get_param(GEMINI_TIMEOUT_PARAM, '240')))
        except (TypeError, ValueError):
            return 240

    def _gemini_generate(self, parts, system_instruction, call_type, request_summary):
        api_key = self._get_param('bo_supplier_automation.gemini_api_key')
        model = self.env['bo.supplier.automation.gemini.model'].resolve_stored_model(
            self._get_param('bo_supplier_automation.gemini_model'),
        )
        if not api_key:
            raise UserError(_('Gemini API Key is not configured.'))
        url = (
            'https://generativelanguage.googleapis.com/v1beta/models/'
            '%s:generateContent?key=%s' % (model, api_key)
        )
        payload = {
            'systemInstruction': {
                'parts': [{'text': system_instruction}],
            },
            'contents': [{'parts': parts}],
            'generationConfig': {
                'responseMimeType': 'application/json',
            },
        }
        timeout = self._get_gemini_timeout()
        response = None
        for attempt in range(3):
            try:
                response = requests.post(url, json=payload, timeout=timeout)
                break
            except (ReadTimeout, ConnectTimeout) as exc:
                _logger.warning(
                    'Gemini API timeout on %s (attempt %s/3, timeout=%ss): %s',
                    call_type, attempt + 1, timeout, exc,
                )
                if attempt >= 2:
                    self.env['bo.supplier.automation.gemini.api.log'].sudo().create({
                        'mail_log_id': self.mail_log.id,
                        'call_type': call_type,
                        'status_code': 'timeout',
                        'tokens_used': 0,
                        'estimated_cost': 0.0,
                        'request_summary': request_summary,
                        'response_summary': str(exc)[:5000],
                    })
                    raise UserError(_(
                        'Gemini no respondió en %(timeout)s segundos tras 3 intentos. '
                        'Suba el timeout en Ajustes → Contabilidad → Supplier Automation '
                        '→ Gemini timeout, o reprocese más tarde.'
                    ) % {'timeout': timeout}) from exc
        status_code = str(response.status_code)
        tokens_used = 0
        estimated_cost = 0.0
        response_text = response.text
        try:
            body = response.json()
            usage = body.get('usageMetadata', {})
            tokens_used = (
                usage.get('promptTokenCount', 0)
                + usage.get('candidatesTokenCount', 0)
            )
            estimated_cost = tokens_used * 0.00000035
            if response.ok:
                candidates = body.get('candidates', [])
                if candidates:
                    gemini_parts = candidates[0].get('content', {}).get('parts', [])
                    if gemini_parts:
                        response_text = gemini_parts[0].get('text', response_text)
        except (ValueError, KeyError, TypeError):
            pass

        self.env['bo.supplier.automation.gemini.api.log'].sudo().create({
            'mail_log_id': self.mail_log.id,
            'call_type': call_type,
            'status_code': status_code,
            'tokens_used': tokens_used,
            'estimated_cost': estimated_cost,
            'request_summary': request_summary,
            'response_summary': response_text[:5000],
        })

        if response.status_code in (402, 429):
            xmlid = (
                'bo_supplier_automation.fail_reason_gemini_quota'
                if response.status_code == 429
                else 'bo_supplier_automation.fail_reason_gemini_payment'
            )
            self._fail(xmlid, response_text)
            return None

        if not response.ok:
            raise UserError(
                _('Gemini API error (%s): %s') % (status_code, response_text)
            )

        try:
            return json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise UserError(_('Gemini returned invalid JSON: %s') % exc) from exc

    def _call_gemini_api(self, pdf_attachment):
        if not pdf_attachment or not pdf_attachment.datas:
            self._fail(
                'bo_supplier_automation.fail_reason_no_attachments',
                _(
                    'No valid PDF, image, Word or text attachment to send '
                    'to Gemini.'
                ),
            )
            return None
        prompt_company = self._prompt_company()
        prompt = get_gemini_extraction_prompt(self.env)
        prompt += build_tax_expert_appendix(
            self._tax_prompt_context(company=prompt_company),
        )
        prompt += build_account_expert_appendix(
            self._accounting_prompt_context(company=prompt_company),
        )
        system_instruction = get_gemini_system_instruction(self.env)
        parts = [{'text': prompt}]
        if self._is_text_document_attachment(pdf_attachment):
            extracted = self._extract_text_from_attachment(pdf_attachment)
            if not extracted:
                self._fail(
                    'bo_supplier_automation.fail_reason_no_attachments',
                    _(
                        'Could not read text from Word/TXT attachment %s.'
                    ) % (pdf_attachment.name or ''),
                )
                return None
            parts.append({
                'text': _(
                    'Document filename: %(name)s\n'
                    'Extracted text content:\n%(content)s'
                ) % {
                    'name': pdf_attachment.name or '',
                    'content': extracted[:120000],
                },
            })
        else:
            pdf_bytes = base64.b64decode(pdf_attachment.datas)
            pdf_b64 = base64.b64encode(pdf_bytes).decode()
            mime_type = self._gemini_media_mime_type(pdf_attachment)
            parts.append({
                'inline_data': {
                    'mime_type': mime_type,
                    'data': pdf_b64,
                },
            })
        data = self._gemini_generate(
            parts=parts,
            system_instruction=system_instruction,
            call_type='extraction',
            request_summary=_('Document extraction + tax expert for %s') % pdf_attachment.name,
        )
        if not data:
            return None
        return parse_gemini_pdf_response(data)

    def _call_gemini_tax_review(self, company, parsed_data, partner=None):
        """Second tax pass for XML (or to confirm PDF) using the company catalog."""
        if not self._get_param('bo_supplier_automation.gemini_api_key'):
            return parsed_data
        if not self._get_valid_attachments():
            _logger.info(
                'Skipping Gemini tax review for mail log %s: no document attachment.',
                self.mail_log.id,
            )
            return parsed_data
        appendix = build_tax_expert_appendix(
            self._tax_prompt_context(company, parsed_data, partner=partner),
        )
        payload = {
            'supplier_vat': parsed_data.get('supplier_vat'),
            'supplier_name': parsed_data.get('supplier_name'),
            'customer_vat': parsed_data.get('customer_vat'),
            'customer_name': parsed_data.get('customer_name'),
            'invoice_ref': parsed_data.get('invoice_ref'),
            'invoice_date': str(parsed_data.get('invoice_date') or ''),
            'amount_total': parsed_data.get('amount_total'),
            'document_kind': parsed_data.get('document_kind'),
            'document_type': parsed_data.get('document_type'),
            'currency_code': parsed_data.get('currency_code'),
            'operation_origin': parsed_data.get('operation_origin'),
            'has_cufe': parsed_data.get('has_cufe'),
            'is_fees': parsed_data.get('is_fees'),
            'service_city': parsed_data.get('service_city'),
            'usa_service_type': parsed_data.get('usa_service_type'),
            'lines': parsed_data.get('lines') or [],
        }
        prompt = GEMINI_TAX_REVIEW_PROMPT % {
            'appendix': appendix,
            'payload': json.dumps(payload, ensure_ascii=False, default=str),
        }
        try:
            data = self._gemini_generate(
                parts=[{'text': prompt}],
                system_instruction=get_gemini_system_instruction(self.env),
                call_type='tax_review',
                request_summary=_('Tax expert review for %s') % (
                    parsed_data.get('invoice_ref') or self.mail_log.name
                ),
            )
        except UserError:
            raise
        if not data:
            return None
        missing = normalize_missing_taxes(
            data.get('impuestos_faltantes') or data.get('missing_taxes') or [],
        )
        parsed_data['missing_taxes'] = missing or parsed_data.get('missing_taxes') or []
        parsed_data['fiscal_analysis'] = (
            data.get('analisis_fiscal')
            or data.get('tax_analysis')
            or parsed_data.get('fiscal_analysis')
            or ''
        )
        parsed_data['taxes_complete'] = not parsed_data['missing_taxes']
        reviewed_lines = data.get('lineas_descripcion') or []
        original_lines = parsed_data.get('lines') or []
        for index, line in enumerate(original_lines):
            review = reviewed_lines[index] if index < len(reviewed_lines) else {}
            if not isinstance(review, dict):
                continue
            # Prefer Gemini taxes when present; empty list falls through so
            # XML/PDF tax_requests already on the line are not wiped.
            raw_taxes = review.get('impuestos')
            if raw_taxes in (None, '', []):
                raw_taxes = review.get('taxes')
            if raw_taxes in (None, '', []):
                raw_taxes = line.get('tax_requests')
            line['tax_requests'] = normalize_tax_requests(raw_taxes)
        return parsed_data

    def _collect_missing_and_line_taxes(self, company, partner, parsed_data, default_product):
        raw_missing = list(parsed_data.get('missing_taxes') or [])
        missing, resolved = self._filter_missing_taxes_against_catalog(
            company, raw_missing,
        )
        if resolved:
            self._apply_resolved_taxes_to_lines(parsed_data, resolved)
        line_taxes = []
        amount_total = parsed_data.get('amount_total') or 0.0
        lines = normalize_invoice_lines(
            parsed_data.get('lines') or [],
            amount_total=amount_total,
        )
        header_requests = parsed_data.get('tax_requests') or []
        for line in lines:
            line_name = line.get('name') or _('Supplier document')
            matched_product = self._match_supplier_product(
                partner,
                company,
                name=line_name,
                code=line.get('code') or '',
            )
            product = matched_product or default_product
            requests = line.get('tax_requests') or []
            if not requests:
                requests = header_requests
            matched_taxes, unmatched = self._match_tax_requests(company, requests)
            for item in unmatched:
                missing.append({
                    'name': item.get('name') or _('Unmatched tax'),
                    'amount': item.get('amount'),
                    'tipo': item.get('tipo') or '',
                    'motivo': _(
                        'Requested on line "%s" but not found in company purchase taxes.'
                    ) % line_name,
                })
            if not requests and product:
                expert_said_no_tax = (
                    parsed_data.get('document_type') == 'pdf'
                    and parsed_data.get('taxes_complete')
                )
                if not expert_said_no_tax:
                    matched_taxes = product.supplier_taxes_id.filtered(
                        lambda tax: (
                            tax.company_id == company
                            and tax.type_tax_use == 'purchase'
                        )
                    )
            line_taxes.append(matched_taxes)
        parsed_data['missing_taxes'] = missing
        parsed_data['taxes_complete'] = not missing
        parsed_data['_line_taxes'] = line_taxes
        # Keep normalized lines (with tax_requests) so later passes do not drop them.
        parsed_data['lines'] = lines
        return missing, line_taxes

    def _ensure_invoice_line_taxes(self, move, line_taxes):
        """Force matched purchase taxes onto product lines after create/PO link."""
        if not move or not line_taxes:
            return
        invoice_lines = move.invoice_line_ids.filtered(
            lambda line: not line.display_type
        )
        for index, taxes in enumerate(line_taxes):
            if index >= len(invoice_lines) or not taxes:
                continue
            line = invoice_lines[index]
            if set(line.tax_ids.ids) == set(taxes.ids):
                continue
            line.with_context(bo_sa_skip_change_log=True).write({
                'tax_ids': [(6, 0, taxes.ids)],
            })

    def _is_duplicate(self, company, parsed_data):
        Move = self.env['account.move'].sudo()
        domain = [
            ('company_id', '=', company.id),
            ('move_type', 'in', ('in_invoice', 'in_refund')),
        ]
        if parsed_data.get('cufe'):
            existing = Move.search(domain + [
                ('ref', '=', parsed_data['cufe']),
            ], limit=1)
            if existing:
                return True
        supplier_vat = self._normalize_vat(parsed_data.get('supplier_vat'))
        partner = self.env['res.partner'].sudo().search([
            ('vat', 'ilike', supplier_vat),
        ], limit=1) if supplier_vat else False
        invoice_ref = parsed_data.get('invoice_ref')
        if partner and invoice_ref:
            existing = Move.search(domain + [
                ('partner_id', '=', partner.id),
                ('ref', '=', invoice_ref),
            ], limit=1)
            if existing:
                return True
        return False

    def _get_or_create_partner(self, vat, company, supplier_name=None):
        """Deprecated wrapper: find only, never create."""
        partner, _match = self._find_supplier_partner(
            company,
            vat=vat,
            supplier_name=supplier_name,
        )
        return partner

    def _partner_domain_for_company(self, company):
        return [
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
        ]

    def _name_token_overlap(self, left, right):
        left_tokens = {
            tok for tok in re.split(r'\W+', self._normalize_match_text(left) or '')
            if len(tok) >= 3
        }
        right_tokens = {
            tok for tok in re.split(r'\W+', self._normalize_match_text(right) or '')
            if len(tok) >= 3
        }
        if not left_tokens or not right_tokens:
            return 0.0
        return len(left_tokens & right_tokens) / float(
            max(len(left_tokens), len(right_tokens))
        )

    def _find_supplier_partner(self, company, vat='', supplier_name='', email=''):
        """Locate an existing vendor. Never creates partners.

        Match order (OR — either criterion is enough):
        1. Document number / NIT / VAT
        2. Partner name (exact, then strong token overlap)

        Email is intentionally ignored (frequent typos in supplier mailboxes).
        """
        del email  # email matching disabled by product rule
        Partner = self.env['res.partner'].sudo()
        domain_company = self._partner_domain_for_company(company)

        vat = vat or ''
        if self._normalize_vat(vat):
            base = self._vat_base(vat) or self._vat_digits(vat)
            candidates = Partner.search(
                domain_company + [('vat', '!=', False)] + (
                    [('vat', 'ilike', base)] if base else []
                ),
            )
            # Fallback scan if ilike base returned nothing (unusual formats).
            if not candidates and base:
                candidates = Partner.search(domain_company + [('vat', '!=', False)])
            for partner in candidates:
                if self._vats_match(partner.vat, vat):
                    return partner, {
                        'field': 'vat',
                        'field_label': _('Document number / NIT'),
                        'document_value': vat,
                        'odoo_value': partner.vat or '',
                        'partner_id': partner.id,
                        'partner_name': partner.display_name,
                        'reason': _(
                            'Assigned by document number match '
                            '(document=%(doc)s → Odoo VAT=%(vat)s).'
                        ) % {
                            'doc': vat,
                            'vat': partner.vat or '',
                        },
                    }

        norm_name = self._normalize_match_text(supplier_name)
        if norm_name and len(norm_name) >= 3:
            name_clean = (supplier_name or '').strip()
            candidates = Partner.search(
                domain_company + [('name', '=ilike', name_clean)],
                limit=20,
            )
            if not candidates:
                candidates = Partner.search(
                    domain_company + [('name', 'ilike', name_clean)],
                    limit=50,
                )
            best = self.env['res.partner']
            best_score = 0.0
            best_label = _('Vendor name')
            for partner in candidates:
                commercial = partner.commercial_partner_id or partner
                for target, label in (
                    (partner, _('Vendor name (exact)')),
                    (commercial, _('Vendor name (commercial entity)')),
                ):
                    if self._normalize_match_text(target.name) == norm_name:
                        return target, {
                            'field': 'name',
                            'field_label': label,
                            'document_value': supplier_name,
                            'odoo_value': target.name,
                            'partner_id': target.id,
                            'partner_name': target.display_name,
                            'reason': _(
                                'Assigned by exact vendor name match '
                                '(document=%(doc)s → Odoo=%(name)s). '
                                'Document number was not used or did not match.'
                            ) % {
                                'doc': supplier_name,
                                'name': target.name,
                            },
                        }
                    score = self._name_token_overlap(supplier_name, target.name)
                    if score > best_score:
                        best = target
                        best_score = score
                        best_label = _('Vendor name (token overlap)')
            if best and best_score >= 0.55:
                return best, {
                    'field': 'name',
                    'field_label': best_label,
                    'document_value': supplier_name,
                    'odoo_value': best.name,
                    'partner_id': best.id,
                    'partner_name': best.display_name,
                    'score': best_score,
                    'reason': _(
                        'Assigned by vendor name similarity '
                        '(score=%(score).0f%%, document=%(doc)s → Odoo=%(name)s). '
                        'Document number was not used or did not match. '
                        'Email was not considered.'
                    ) % {
                        'score': best_score * 100,
                        'doc': supplier_name,
                        'name': best.name,
                    },
                }

        return self.env['res.partner'], False

    def _log_supplier_assignment(self, partner, supplier_match, parsed_data):
        """Persist why the supplier was assigned into the Gemini API log."""
        if not partner or not supplier_match:
            return
        reason = supplier_match.get('reason') or _(
            'Assigned by %(field)s (document=%(doc)s → Odoo=%(odoo)s / %(partner)s).'
        ) % {
            'field': supplier_match.get('field_label') or supplier_match.get('field'),
            'doc': supplier_match.get('document_value') or '-',
            'odoo': supplier_match.get('odoo_value') or '-',
            'partner': supplier_match.get('partner_name') or partner.display_name,
        }
        supplier_match['reason'] = reason
        self.env['bo.supplier.automation.gemini.api.log'].sudo().create({
            'mail_log_id': self.mail_log.id,
            'call_type': 'supplier_match',
            'status_code': 'ok',
            'request_summary': _(
                'Supplier assignment for document NIT=%(vat)s name=%(name)s'
            ) % {
                'vat': parsed_data.get('supplier_vat') or '-',
                'name': parsed_data.get('supplier_name') or '-',
            },
            'response_summary': reason,
        })
        self.mail_log.message_post(
            body=_('<b>Supplier assignment</b>: %s') % reason,
            subtype_xmlid='mail.mt_note',
        )

    def _active_currency_codes_text(self):
        currencies = self.env['res.currency'].sudo().search([('active', '=', True)])
        return ', '.join(currencies.mapped('name')) or 'COP'

    def _get_uvt_amount(self):
        return self._get_param(
            'bo_supplier_automation.uvt_amount',
            DEFAULT_UVT_AMOUNT,
        ) or DEFAULT_UVT_AMOUNT

    def _partner_city(self, partner):
        if not partner:
            return ''
        city = partner.city or ''
        if not city and 'city_id' in partner._fields and partner.city_id:
            city = partner.city_id.display_name
        return city or ''

    def _partner_person_type(self, partner):
        if not partner:
            return ''
        country_code = partner.country_id.code if partner.country_id else ''
        if country_code and country_code != 'CO':
            return 'exterior'
        return 'juridica' if partner.is_company else 'natural'

    def _classify_document_kind(self, parsed_data):
        """FE with CUFE → invoice; no FE / DS / cuenta de cobro → support_document.

        Foreign invoices stay as invoice (no DIAN acknowledgment).
        Document numbers starting with CC (cuenta de cobro) are support docs.
        """
        type_code = str(parsed_data.get('invoice_type_code') or '').strip()
        origin = (parsed_data.get('operation_origin') or '').strip().lower()
        cufe = (parsed_data.get('cufe') or '').strip()
        has_cufe = bool(cufe) or _as_bool(parsed_data.get('has_cufe'))
        electronic = _as_bool(parsed_data.get('is_electronic_invoicer'))
        kind = normalize_document_kind(
            parsed_data.get('document_kind') or parsed_data.get('document_kind_label'),
        )
        invoice_ref = parsed_data.get('invoice_ref') or ''
        looks_like_cc = self._looks_like_cuenta_cobro_ref(invoice_ref)
        if not looks_like_cc and self.mail_log and self.mail_log.attachment_ids:
            looks_like_cc = any(
                self._looks_like_cuenta_cobro_ref(att.name)
                for att in self.mail_log.attachment_ids
            )
        if type_code in SUPPORT_DOCUMENT_TYPE_CODES:
            kind = 'support_document'
        elif looks_like_cc and not has_cufe:
            kind = 'support_document'
            parsed_data['document_kind_label'] = (
                parsed_data.get('document_kind_label') or 'cuenta_cobro'
            )
        elif origin == 'exterior':
            kind = 'invoice'
        elif kind == 'invoice' and not has_cufe and not electronic:
            kind = 'support_document'
        elif not parsed_data.get('document_kind') and not has_cufe:
            kind = 'support_document'
        parsed_data['document_kind'] = kind
        parsed_data['has_cufe'] = has_cufe
        if kind == 'support_document' and not parsed_data.get('document_kind_label'):
            parsed_data['document_kind_label'] = 'documento_soporte'
        return kind

    def _is_exterior_document(self, parsed_data):
        """True when the supplier invoice is from outside Colombia."""
        origin = (parsed_data.get('operation_origin') or '').strip().lower()
        if origin == 'exterior':
            return True
        country = (parsed_data.get('supplier_country') or '').strip().upper()
        if country and country != 'CO':
            return True
        person_type = (parsed_data.get('supplier_person_type') or '').strip().lower()
        return person_type == 'exterior'

    def _resolve_currency(self, company, parsed_data, partner=None):
        """Return (currency, error). Empty error means the currency is valid."""
        code = (parsed_data.get('currency_code') or '').strip().upper()
        Currency = self.env['res.currency'].sudo()
        if code:
            currency = Currency.with_context(active_test=False).search(
                [('name', '=', code)],
                limit=1,
            )
            if not currency:
                return Currency, _(
                    'Currency %s is not available in the system. '
                    'Activate it in Accounting or correct the document.'
                ) % code
            if not currency.active:
                return Currency, _(
                    'Currency %s exists but is not active. '
                    'Activate it before processing this document.'
                ) % code
            return currency, ''
        if partner and partner.country_id and partner.country_id.currency_id:
            country_currency = partner.country_id.currency_id
            if country_currency.active:
                return country_currency, ''
        return company.currency_id, ''

    def _should_send_dian_ack(self, parsed_data):
        """RADIAN 030 only for Colombian electronic invoices registered in DIAN.

        Foreign invoices must not receive DIAN acknowledgment events.
        """
        if parsed_data.get('document_type') != 'xml':
            return False
        if parsed_data.get('document_kind') != 'invoice':
            return False
        if not (parsed_data.get('cufe') or '').strip():
            return False
        if self._is_exterior_document(parsed_data):
            return False
        return True

    def _journal_from_param(self, company, param_key):
        """Legacy global param, only if the journal belongs to this company."""
        raw_id = self._get_param(param_key)
        if not raw_id:
            return self.env['account.journal']
        try:
            journal = self.env['account.journal'].sudo().browse(int(raw_id))
        except (TypeError, ValueError):
            return self.env['account.journal']
        return self._company_purchase_journal(company, journal)

    def _company_purchase_journal(self, company, journal):
        if (
            journal
            and journal.exists()
            and journal.type == 'purchase'
            and journal.company_id == company
        ):
            return journal
        return self.env['account.journal']

    def _resolve_journal(self, company, parsed_data):
        """Pick the company's purchase journal from AI/XML document kind."""
        document_kind = self._classify_document_kind(parsed_data)
        company = company.sudo()
        invoice_journal = self._company_purchase_journal(
            company, company.supplier_automation_invoice_journal_id,
        ) or self._journal_from_param(
            company, 'bo_supplier_automation.invoice_journal_id',
        )
        support_journal = self._company_purchase_journal(
            company, company.supplier_automation_support_journal_id,
        ) or self._journal_from_param(
            company, 'bo_supplier_automation.default_journal_id',
        )

        if document_kind == 'invoice':
            journal = invoice_journal or support_journal
        else:
            journal = support_journal or invoice_journal

        if not journal:
            journal = self.env['account.journal'].sudo().search([
                ('type', '=', 'purchase'),
                ('company_id', '=', company.id),
            ], limit=1)
        return journal, document_kind

    def _normalize_match_text(self, value):
        text = (value or '').strip().lower()
        replacements = (
            ('á', 'a'), ('é', 'e'), ('í', 'i'), ('ó', 'o'), ('ú', 'u'),
            ('ü', 'u'), ('ñ', 'n'),
        )
        for src, dst in replacements:
            text = text.replace(src, dst)
        return re.sub(r'\s+', ' ', text)

    def _normalize_match_code(self, value):
        """Alphanumeric vendor code (ignores dashes/spaces)."""
        return re.sub(r'[^a-z0-9]', '', self._normalize_match_text(value))

    def _strip_temporal_tokens(self, value):
        """Remove month names and years so 'Hosting agosto 2026' → 'hosting'."""
        norm = self._normalize_match_text(value)
        if not norm:
            return ''
        kept = []
        for token in norm.split():
            bare = token.strip('.,;:()/[]{}')
            if not bare:
                continue
            if bare in MONTH_NAME_TOKENS:
                continue
            if YEAR_TOKEN_RE.match(bare):
                continue
            kept.append(bare)
        return ' '.join(kept)

    def _texts_match(self, left, right, min_len=3):
        """Same strategy as company synonyms: exact, then contains."""
        if not left or not right:
            return False
        if left == right:
            return True
        if len(left) < min_len or len(right) < min_len:
            return False
        return left in right or right in left

    def _ilike_pair_variants(self, invoice_name, candidate_name):
        """Normalized text pairs to compare like SQL ILIKE (with/without period)."""
        invoice_raw = self._normalize_match_text(invoice_name)
        candidate_raw = self._normalize_match_text(candidate_name)
        if not invoice_raw or not candidate_raw:
            return []
        invoice_clean = self._strip_temporal_tokens(invoice_raw) or invoice_raw
        candidate_clean = self._strip_temporal_tokens(candidate_raw) or candidate_raw
        pairs = [
            (invoice_raw, candidate_raw),
            (invoice_clean, candidate_clean),
            (invoice_clean, candidate_raw),
            (invoice_raw, candidate_clean),
        ]
        # Unique while preserving order.
        seen = set()
        result = []
        for pair in pairs:
            if pair in seen or not pair[0] or not pair[1]:
                continue
            seen.add(pair)
            result.append(pair)
        return result

    def _product_name_match_score(self, invoice_name, candidate_name, min_len=3):
        """Score product matching like SQL ILIKE on the vendor/product name.

        Examples (longest candidate wins when several match):
        - "Hosting agosto 2026" ILIKE "%Hosting%"
        - "Mantenimiento y servicios Junio 2026"
          ILIKE "%Mantenimiento y servicios%"
        - "Cobro de servicios de desarrollo para procesos de Toyota"
          ILIKE "%Cobro de servicios de desarrollo%"
        """
        best = 0
        for invoice, candidate in self._ilike_pair_variants(invoice_name, candidate_name):
            if len(candidate) < min_len and len(invoice) < min_len:
                continue
            if candidate == invoice:
                best = max(best, 1000 + len(candidate))
                continue
            # ILIKE '%candidate%' — product name is part of the invoice line.
            if len(candidate) >= min_len and candidate in invoice:
                best = max(best, 900 + len(candidate))
                continue
            # ILIKE '%invoice%' — invoice text is part of the registered name.
            if len(invoice) >= min_len and invoice in candidate:
                best = max(best, 850 + len(invoice))
                continue

            invoice_tokens = invoice.split()
            candidate_tokens = candidate.split()
            if not candidate_tokens or not invoice_tokens:
                continue
            # Contiguous phrase: candidate words appear in order inside invoice.
            cand_len = len(candidate_tokens)
            for start in range(0, len(invoice_tokens) - cand_len + 1):
                window = invoice_tokens[start:start + cand_len]
                if window == candidate_tokens:
                    best = max(best, 880 + len(candidate))
                    break

            skip = {
                'de', 'la', 'el', 'en', 'y', 'a', 'o', 'del', 'los', 'las',
                'the', 'of', 'and', 'para', 'por', 'con',
            }
            cand_sig = [t for t in candidate_tokens if t not in skip and len(t) >= 3]
            inv_sig = [t for t in invoice_tokens if t not in skip and len(t) >= 3]
            if cand_sig and all(token in inv_sig for token in cand_sig):
                # Keep order of significant tokens from the candidate inside invoice.
                inv_idx = 0
                ordered = True
                for token in cand_sig:
                    try:
                        found_at = inv_sig.index(token, inv_idx)
                    except ValueError:
                        ordered = False
                        break
                    inv_idx = found_at + 1
                if ordered:
                    best = max(best, 750 + (20 * len(cand_sig)) + len(candidate))
        return best

    def _product_from_sellerinfo(self, seller):
        """Resolve the Odoo product linked on Purchase > Vendors (product.supplierinfo)."""
        if seller.product_id:
            return seller.product_id
        if seller.product_tmpl_id:
            variants = seller.product_tmpl_id.product_variant_ids
            return variants[:1]
        return self.env['product.product']

    def _vendor_sellerinfo(self, partner, company):
        """Vendor pricelist rows of this supplier (Odoo product.supplierinfo)."""
        if not partner:
            return self.env['product.supplierinfo']
        commercial = partner.commercial_partner_id or partner
        today = fields.Date.context_today(partner)
        return self.env['product.supplierinfo'].sudo().search([
            ('partner_id', 'child_of', commercial.id),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
            '|',
            ('date_start', '=', False),
            ('date_start', '<=', today),
            '|',
            ('date_end', '=', False),
            ('date_end', '>=', today),
        ])

    def _seller_name_candidates(self, seller):
        """Vendor product name first, then Odoo product/template names."""
        product = self._product_from_sellerinfo(seller)
        return [
            seller.product_name or '',
            product.name if product else '',
            product.product_tmpl_id.name if product else '',
            product.display_name if product else '',
        ]

    def _match_supplier_product(self, partner, company, name='', code=''):
        """Map invoice line to product; returns product only (compat)."""
        product, _info = self._match_supplier_product_detailed(
            partner, company, name=name, code=code,
        )
        return product

    def _match_supplier_product_detailed(self, partner, company, name='', code=''):
        """Map invoice line to product and describe which field matched."""
        empty = self.env['product.product']
        sellers = self._vendor_sellerinfo(partner, company)
        if not sellers:
            return empty, False

        norm_code = self._normalize_match_code(code)
        norm_name = self._normalize_match_text(name)

        if norm_code:
            for seller in sellers:
                seller_code = self._normalize_match_code(seller.product_code)
                if seller_code and seller_code == norm_code:
                    product = self._product_from_sellerinfo(seller)
                    if product:
                        return product, {
                            'field': 'product_code',
                            'field_label': _('Vendor product code'),
                            'document_value': code,
                            'odoo_value': seller.product_code or '',
                            'product_id': product.id,
                            'product_name': product.display_name,
                            'line_name': name,
                        }

        if norm_name:
            for seller in sellers:
                for candidate in self._seller_name_candidates(seller):
                    vendor_name = self._normalize_match_text(candidate)
                    if vendor_name and vendor_name == norm_name:
                        product = self._product_from_sellerinfo(seller)
                        if product:
                            field = (
                                'product_name'
                                if candidate == (seller.product_name or '')
                                else 'product_odoo_name'
                            )
                            return product, {
                                'field': field,
                                'field_label': (
                                    _('Vendor product name (exact)')
                                    if field == 'product_name'
                                    else _('Odoo product name (exact)')
                                ),
                                'document_value': name,
                                'odoo_value': candidate,
                                'product_id': product.id,
                                'product_name': product.display_name,
                                'line_name': name,
                            }

            best_seller = self.env['product.supplierinfo']
            best_score = 0
            best_candidate = ''
            for seller in sellers:
                for candidate in self._seller_name_candidates(seller):
                    if not candidate:
                        continue
                    score = self._product_name_match_score(norm_name, candidate)
                    if score > best_score:
                        best_score = score
                        best_seller = seller
                        best_candidate = candidate
            if best_seller and best_score >= 750:
                product = self._product_from_sellerinfo(best_seller)
                if product:
                    field = (
                        'product_name_ilike'
                        if best_candidate == (best_seller.product_name or '')
                        else 'product_odoo_name_ilike'
                    )
                    return product, {
                        'field': field,
                        'field_label': (
                            _('Vendor product name (partial / ILIKE)')
                            if field == 'product_name_ilike'
                            else _('Odoo product name (partial / ILIKE)')
                        ),
                        'document_value': name,
                        'odoo_value': best_candidate,
                        'product_id': product.id,
                        'product_name': product.display_name,
                        'line_name': name,
                        'score': best_score,
                    }

        return empty, False

    def _format_matching_trace_html(self, parsed_data):
        """Human-readable match trace for chatter / fiscal notes."""
        blocks = []
        company_match = parsed_data.get('_company_match') or {}
        if company_match:
            blocks.append(_(
                '<b>Company match</b>: field <b>%(field)s</b> '
                '(document=%(doc)s → Odoo=%(odoo)s / %(company)s)'
            ) % {
                'field': company_match.get('field_label') or company_match.get('field'),
                'doc': company_match.get('document_value') or '-',
                'odoo': company_match.get('odoo_value') or '-',
                'company': company_match.get('company_name') or '-',
            })
        supplier_match = parsed_data.get('_supplier_match') or {}
        if supplier_match:
            reason = supplier_match.get('reason')
            if reason:
                blocks.append(_('<b>Supplier match</b>: %s') % reason)
            else:
                blocks.append(_(
                    '<b>Supplier match</b>: field <b>%(field)s</b> '
                    '(document=%(doc)s → Odoo=%(odoo)s / %(partner)s)'
                ) % {
                    'field': (
                        supplier_match.get('field_label')
                        or supplier_match.get('field')
                    ),
                    'doc': supplier_match.get('document_value') or '-',
                    'odoo': supplier_match.get('odoo_value') or '-',
                    'partner': supplier_match.get('partner_name') or '-',
                })
        for item in parsed_data.get('_product_matches') or []:
            blocks.append(_(
                '<b>Product match</b> for line "%(line)s": field <b>%(field)s</b> '
                '(document=%(doc)s → Odoo=%(odoo)s / %(product)s)'
            ) % {
                'line': item.get('line_name') or '-',
                'field': item.get('field_label') or item.get('field'),
                'doc': item.get('document_value') or '-',
                'odoo': item.get('odoo_value') or '-',
                'product': item.get('product_name') or '-',
            })
        return '<br/>'.join(blocks)

    def _prepare_invoice_line_vals(self, partner, company, parsed_data, default_product):
        """Build invoice lines, linking Odoo products via vendor pricelist names."""
        amount_total = parsed_data.get('amount_total') or 0.0
        raw_lines = parsed_data.get('lines') or []
        lines = normalize_invoice_lines(raw_lines, amount_total=amount_total)
        line_vals = []
        matched_names = []
        product_matches = []
        account_notes = []
        purchase_order = self.mail_log.purchase_order_id.sudo()
        keep_po_analytic = bool(purchase_order)
        po_lines = self._po_lines_for_bill_link(purchase_order)
        analytic = self.env['account.analytic.account']
        analytic_note = ''
        if not keep_po_analytic:
            hints = self._extract_cost_center_hint(parsed_data)
            analytic_id = self._extract_cost_center_id(parsed_data)
            analytic, analytic_note = self._match_analytic_account(
                company, hints, analytic_id=analytic_id,
            )
            if analytic_note:
                account_notes.append(analytic_note)
            elif hints or analytic_id:
                account_notes.append(_(
                    'No reliable analytic / cost-center match for hints: %(hints)s. '
                    'Left empty so accounting can assign the correct center.'
                ) % {
                    'hints': ', '.join(hints) if hints else (
                        'id=%s' % analytic_id
                    ),
                })
            parsed_data['_matched_analytic_account'] = analytic
            parsed_data['_analytic_match_note'] = analytic_note

        def _seed_po_analytic(vals, index):
            """Seed analytic_distribution from the PO for cuenta de cobro / AI lines.

            Final values are re-asserted in `_link_bill_to_purchase_order` after
            matching the bill line to the purchase line.
            """
            if (
                not keep_po_analytic
                or 'analytic_distribution' not in self.env['account.move.line']._fields
                or not po_lines
            ):
                return
            po_line = po_lines[index] if index < len(po_lines) else po_lines[:1]
            po_analytic = self._po_line_analytic_distribution(po_line)
            if po_analytic:
                vals['analytic_distribution'] = po_analytic

        for index, line in enumerate(lines):
            line_name = line.get('name') or _('Supplier document')
            matched, match_info = self._match_supplier_product_detailed(
                partner,
                company,
                name=line_name,
                code=line.get('code') or '',
            )
            product = matched or default_product
            vals = {
                'name': line_name,
                'quantity': line.get('quantity') or 1.0,
                'price_unit': line.get('price_unit') or 0.0,
            }
            if matched:
                vals['product_id'] = matched.id
                matched_names.append(matched.display_name)
                if match_info:
                    product_matches.append(match_info)
            elif product:
                vals['product_id'] = product.id
                if not line.get('name'):
                    vals['name'] = product.name
                product_matches.append({
                    'field': 'default_product',
                    'field_label': _('Default expense product (no vendor match)'),
                    'document_value': line_name,
                    'odoo_value': product.display_name,
                    'product_id': product.id,
                    'product_name': product.display_name,
                    'line_name': line_name,
                })
            account, account_reason = self._match_expense_account(
                company,
                code=line.get('account_code') or parsed_data.get('account_code'),
                name=line.get('account_name') or parsed_data.get('account_name'),
                product=product,
                line_name=line_name,
            )
            if account:
                vals['account_id'] = account.id
                if account_reason:
                    account_notes.append('%s → %s' % (line_name, account_reason))
            else:
                note = self._format_missing_account_note(
                    company,
                    line_name=line_name,
                    code=line.get('account_code') or parsed_data.get('account_code'),
                    name=line.get('account_name') or parsed_data.get('account_name'),
                    comment=(
                        line.get('account_comment')
                        or parsed_data.get('account_comment')
                        or ''
                    ),
                    match_reason=account_reason,
                )
                if note:
                    account_notes.append(note)
            if keep_po_analytic:
                _seed_po_analytic(vals, index)
            elif (
                analytic
                and 'analytic_distribution' in self.env['account.move.line']._fields
            ):
                vals['analytic_distribution'] = self._analytic_distribution_for(
                    analytic,
                )
            line_taxes = parsed_data.get('_line_taxes')
            if line_taxes is not None and index < len(line_taxes):
                vals['tax_ids'] = [(6, 0, line_taxes[index].ids)]
            line_vals.append((0, 0, vals))

        if not line_vals:
            fallback = {
                'name': _('Supplier document'),
                'quantity': 1.0,
                'price_unit': amount_total,
            }
            if default_product:
                fallback['product_id'] = default_product.id
                fallback['name'] = default_product.name
            account, account_reason = self._match_expense_account(
                company,
                code=parsed_data.get('account_code'),
                name=parsed_data.get('account_name'),
                product=default_product,
                line_name=fallback['name'],
            )
            if account:
                fallback['account_id'] = account.id
                if account_reason:
                    account_notes.append(account_reason)
            else:
                note = self._format_missing_account_note(
                    company,
                    line_name=fallback['name'],
                    code=parsed_data.get('account_code'),
                    name=parsed_data.get('account_name'),
                    comment=parsed_data.get('account_comment') or '',
                    match_reason=account_reason,
                )
                if note:
                    account_notes.append(note)
            if keep_po_analytic:
                _seed_po_analytic(fallback, 0)
            elif (
                analytic
                and 'analytic_distribution' in self.env['account.move.line']._fields
            ):
                fallback['analytic_distribution'] = self._analytic_distribution_for(
                    analytic,
                )
            line_vals.append((0, 0, fallback))

        parsed_data['_product_matches'] = product_matches
        parsed_data['_account_notes'] = account_notes
        return line_vals, matched_names

    def _create_vendor_bill(self, company, parsed_data, manual_review=False, chatter_msg=None):
        product_param = self._get_param(
            'bo_supplier_automation.default_product_id',
        )
        journal, document_kind = self._resolve_journal(company, parsed_data)
        default_product = self.env['product.product'].sudo().browse(
            int(product_param) if product_param else 0
        )
        if not default_product.exists():
            default_product = self.env['product.product']

        partner = parsed_data.get('_resolved_partner')
        if not partner:
            partner, supplier_match = self._find_supplier_partner(
                company,
                vat=parsed_data.get('supplier_vat') or '',
                supplier_name=parsed_data.get('supplier_name') or '',
            )
            if supplier_match:
                parsed_data['_supplier_match'] = supplier_match
        purchase_order = self.mail_log.purchase_order_id
        if purchase_order:
            partner = purchase_order.partner_id
            parsed_data['_supplier_match'] = {
                'field': 'purchase_order',
                'field_label': _('Purchase order vendor'),
                'document_value': purchase_order.name,
                'odoo_value': partner.display_name,
                'partner_id': partner.id,
                'partner_name': partner.display_name,
                'reason': _(
                    'Assigned from purchase order %(po)s vendor %(partner)s '
                    '(portal/email linked to this PO; document/name matching '
                    'was overridden).'
                ) % {
                    'po': purchase_order.name,
                    'partner': partner.display_name,
                },
            }
        if not partner:
            raise UserError(_(
                'Supplier not found. The vendor is not created automatically. '
                'Create the supplier in Contacts (document number or name) '
                'and reprocess.'
            ))
        invoice_date = parsed_data.get('invoice_date') or fields.Date.today()
        if isinstance(invoice_date, str):
            try:
                invoice_date = fields.Date.from_string(invoice_date)
            except ValueError:
                invoice_date = fields.Date.today()

        line_vals, matched_names = self._prepare_invoice_line_vals(
            partner, company, parsed_data, default_product,
        )

        move_vals = {
            'move_type': 'in_invoice',
            'company_id': company.id,
            'journal_id': journal.id if journal else False,
            'partner_id': partner.id,
            'ref': parsed_data.get('invoice_ref') or parsed_data.get('cufe'),
            'invoice_date': invoice_date,
            'date': invoice_date,
            'mail_log_id': self.mail_log.id,
            'invoice_line_ids': line_vals,
            'fiscal_analysis': parsed_data.get('fiscal_analysis') or False,
        }
        if parsed_data.get('currency_id'):
            move_vals['currency_id'] = parsed_data['currency_id']
        if purchase_order:
            move_vals['invoice_origin'] = purchase_order.name
        # Jorels / DIAN: mark purchase bills from abroad as out of country.
        is_exterior = self._is_exterior_document(parsed_data)
        if is_exterior and 'is_out_country' in self.env['account.move']._fields:
            move_vals['is_out_country'] = True
        move = self.env['account.move'].sudo().with_company(company).with_context(
            bo_sa_skip_change_log=True,
        ).create(move_vals)
        self._ensure_invoice_line_taxes(move, parsed_data.get('_line_taxes'))
        if (
            is_exterior
            and 'is_out_country' in move._fields
            and not move.is_out_country
        ):
            move.with_context(bo_sa_skip_change_log=True).write({
                'is_out_country': True,
            })

        # Jorels: force resolution/type after create so documento soporte journals
        # with resolution_invoice_id are not left empty by the compute race.
        if (
            journal
            and 'resolution_id' in move._fields
            and hasattr(move, '_compute_resolution')
        ):
            move.invalidate_recordset([
                'resolution_id',
                'ei_type_document',
                'ei_type_document_id',
            ])
            move._compute_resolution()
            if hasattr(move, '_compute_ei_type_document'):
                move._compute_ei_type_document()

        kind_label = {
            'invoice': _('Invoice (factura)'),
            'support_document': _('Support document (documento soporte / cuenta de cobro)'),
        }.get(document_kind, document_kind)
        journal_name = journal.display_name if journal else _('N/A')
        classification_msg = _(
            'Document classified as <b>%(kind)s</b>. '
            'Journal applied: <b>%(journal)s</b>.'
        ) % {'kind': kind_label, 'journal': journal_name}
        if (
            'resolution_id' in move._fields
            and move.resolution_id
        ):
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('DIAN resolution applied: <b>%s</b>.') % (
                    move.resolution_id.display_name
                ),
            )
        elif (
            document_kind == 'support_document'
            and journal
            and 'resolution_invoice_id' in journal._fields
            and not journal.resolution_invoice_id
        ):
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _(
                    'Warning: support journal <b>%s</b> has no invoice/DIAN '
                    'resolution configured.'
                ) % journal_name,
            )
        if is_exterior:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _(
                    'Foreign supplier invoice: marked as '
                    '<b>out of the country</b> (DIAN / Jorels).'
                ),
            )
        if matched_names:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('Matched Odoo product(s): %s') % ', '.join(matched_names),
            )
        account_notes = parsed_data.get('_account_notes') or []
        if account_notes:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('Accounting mapping:<br/>%s') % '<br/>'.join(
                    '- %s' % note for note in account_notes
                ),
            )
            # Keep AI / PUC mapping notes on the bill fiscal analysis field.
            fiscal = (parsed_data.get('fiscal_analysis') or '').strip()
            mapping_plain = '\n'.join('- %s' % note for note in account_notes)
            parsed_data['fiscal_analysis'] = (
                '%s\n\n%s\n%s' % (
                    fiscal,
                    _('Accounting mapping:'),
                    mapping_plain,
                )
            ).strip() if fiscal else '%s\n%s' % (
                _('Accounting mapping:'),
                mapping_plain,
            )
            if 'fiscal_analysis' in move._fields:
                move.with_context(bo_sa_skip_change_log=True).write({
                    'fiscal_analysis': parsed_data['fiscal_analysis'],
                })
        account_warnings = self._validate_invoice_accounts(move, company)
        if account_warnings:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('Accounting review:<br/>%s') % '<br/>'.join(
                    '- %s' % note for note in account_warnings
                ),
            )
            if not manual_review:
                move.write({'state': 'manual_review'})
                manual_review = True
        match_trace = self._format_matching_trace_html(parsed_data)
        if match_trace:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('Matching trace:<br/>%s') % match_trace,
            )
            fiscal = parsed_data.get('fiscal_analysis') or ''
            plain_trace = match_trace.replace('<b>', '').replace('</b>', '').replace('<br/>', '\n')
            parsed_data['fiscal_analysis'] = (
                '%s\n\n%s' % (fiscal, plain_trace)
            ).strip() if fiscal else plain_trace
            if 'fiscal_analysis' in move._fields:
                move.with_context(bo_sa_skip_change_log=True).write({
                    'fiscal_analysis': parsed_data['fiscal_analysis'],
                })
        if chatter_msg:
            chatter_msg = '%s<br/>%s' % (chatter_msg, classification_msg)
        else:
            chatter_msg = classification_msg

        if manual_review:
            move.write({'state': 'manual_review'})
        if chatter_msg:
            move.message_post(body=chatter_msg, subtype_xmlid='mail.mt_note')
        return move

    def _is_expired_document(self, invoice_date):
        if isinstance(invoice_date, str):
            try:
                invoice_date = fields.Date.from_string(invoice_date)
            except ValueError:
                return False
        if not invoice_date:
            return False
        first_day_month = date.today().replace(day=1)
        return invoice_date < first_day_month

    def _validate_purchase_order_context(self, parsed_data, target_company):
        """When the log is tied to a PO, enforce vendor/company and one bill per order."""
        purchase_order = self.mail_log.purchase_order_id
        if not purchase_order and self._is_purchase_order_required():
            purchase_order = self._find_confirmed_purchase_order(
                parsed_data, target_company,
            )
            if purchase_order:
                self.mail_log.write({'purchase_order_id': purchase_order.id})
            else:
                return self._fail_i18n(
                    'bo_supplier_automation.fail_reason_po_required',
                    'A confirmed purchase order is required for email intake. '
                    'Include the order number in the XML OrderReference or in '
                    'the email subject.',
                )
        if not purchase_order:
            return True
        purchase_order = purchase_order.sudo()
        if purchase_order.state not in ('purchase', 'done'):
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_already_processed',
                'Purchase order %s is not confirmed.',
                purchase_order.name,
            )
        if purchase_order.company_id != target_company:
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_company_mismatch',
                'The document belongs to company %(doc)s but purchase '
                'order %(po)s is for %(company)s.',
                {
                    'doc': target_company.display_name,
                    'po': purchase_order.name,
                    'company': purchase_order.company_id.display_name,
                },
            )
        po_vat = (
            purchase_order.partner_id.commercial_partner_id.vat
            or purchase_order.partner_id.vat
        )
        doc_vat = parsed_data.get('supplier_vat')
        if not self._vats_match(po_vat, doc_vat):
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_vat_mismatch',
                'Supplier NIT on the document (%(doc)s) does not match '
                'the purchase order vendor (%(po)s).',
                {
                    'doc': parsed_data.get('supplier_vat') or '-',
                    'po': purchase_order.partner_id.vat or '-',
                },
            )
        existing = self.env['bo.supplier.automation.mail.log'].sudo().search([
            ('purchase_order_id', '=', purchase_order.id),
            ('state', '=', 'processed'),
            ('id', '!=', self.mail_log.id),
        ], limit=1)
        if existing:
            return self._fail_i18n(
                'bo_supplier_automation.fail_reason_po_already_processed',
                'Purchase order %s already has a processed vendor bill.',
                purchase_order.name,
            )
        return True

    def _is_purchase_order_required(self):
        return self._get_param(
            'bo_supplier_automation.require_purchase_order',
            'False',
        ) == 'True'

    def _purchase_order_name_candidates(self, parsed_data):
        names = []
        for key in ('purchase_order', 'order_reference', 'purchase_order_name'):
            value = (parsed_data.get(key) or '').strip()
            if value:
                names.append(value)
        haystack = self.mail_log.name or ''
        names.extend(re.findall(r'\b[A-Za-z]{0,5}[-/]?\d{3,}\b', haystack))
        unique = []
        seen = set()
        for name in names:
            key = name.strip().upper()
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append(name.strip())
        return unique

    def _find_confirmed_purchase_order(self, parsed_data, target_company):
        """Match a confirmed PO from XML OrderReference or email subject."""
        PurchaseOrder = self.env['purchase.order'].sudo()
        domain = [
            ('company_id', '=', target_company.id),
            ('state', 'in', ('purchase', 'done')),
        ]
        orders = PurchaseOrder.browse()
        for name in self._purchase_order_name_candidates(parsed_data):
            found = PurchaseOrder.search(domain + [('name', '=ilike', name)], limit=2)
            orders |= found
        vat = self._normalize_vat(parsed_data.get('supplier_vat'))
        if vat and orders:
            matched = orders.filtered(
                lambda po: self._vats_match(
                    po.partner_id.commercial_partner_id.vat or po.partner_id.vat,
                    parsed_data.get('supplier_vat'),
                )
            )
            if matched:
                orders = matched
        if len(orders) == 1:
            return orders
        return PurchaseOrder.browse()

    def _link_bill_to_purchase_order(self, move, line_taxes=None, parsed_data=None):
        """Bind vendor bill lines to the purchase order so invoice_ids updates.

        For AI-built cuentas de cobro / documento soporte, also copies each
        matched PO line's analytic_distribution onto the bill line (product,
        description, amount or sequential match).
        """
        purchase_order = self.mail_log.purchase_order_id.sudo()
        if not purchase_order or not move:
            return
        po_lines = self._po_lines_for_bill_link(purchase_order)
        invoice_lines = move.invoice_line_ids.filtered(
            lambda line: not line.display_type
        )
        used = self.env['purchase.order.line']
        for invoice_line in invoice_lines:
            match = self._match_invoice_line_to_po_line(
                invoice_line, po_lines, used,
            )
            if not match:
                continue
            line_vals = {'purchase_line_id': match.id}
            # Keep the cost center already set on the purchase order line.
            po_analytic = self._po_line_analytic_distribution(match)
            if (
                po_analytic
                and 'analytic_distribution' in invoice_line._fields
            ):
                line_vals['analytic_distribution'] = po_analytic
            invoice_line.with_context(bo_sa_skip_change_log=True).write(line_vals)
            used |= match
        # Linking purchase_line_id can reset tax_ids from the PO line; restore
        # the taxes matched from the supplier document / Gemini catalog.
        self._ensure_invoice_line_taxes(move, line_taxes)
        # Re-assert PO analytics after purchase_line_id side effects.
        # If the PO line has no cost center, fall back to email/document match.
        fallback_analytic = self.env['account.analytic.account']
        fallback_note = ''
        remaining_po = po_lines - used
        for invoice_line in move.invoice_line_ids.filtered(
            lambda line: not line.display_type
        ):
            po_analytic = self._po_line_analytic_distribution(
                invoice_line.purchase_line_id,
            )
            if (
                not po_analytic
                and not invoice_line.purchase_line_id
                and remaining_po
            ):
                # Cuenta de cobro: AI line still unmatched — donate analytic
                # from the next unused PO line that has a distribution.
                for candidate in remaining_po:
                    candidate_analytic = self._po_line_analytic_distribution(
                        candidate,
                    )
                    if not candidate_analytic:
                        continue
                    invoice_line.with_context(bo_sa_skip_change_log=True).write({
                        'purchase_line_id': candidate.id,
                        'analytic_distribution': candidate_analytic,
                    })
                    used |= candidate
                    remaining_po -= candidate
                    po_analytic = candidate_analytic
                    break
            if (
                po_analytic
                and 'analytic_distribution' in invoice_line._fields
            ):
                if invoice_line.analytic_distribution != po_analytic:
                    invoice_line.with_context(bo_sa_skip_change_log=True).write({
                        'analytic_distribution': po_analytic,
                    })
                continue
            if (
                'analytic_distribution' in invoice_line._fields
                and not invoice_line.analytic_distribution
            ):
                # PO analytic missing: only then use email / Gemini review.
                if not fallback_analytic:
                    hints = self._extract_cost_center_hint(parsed_data or {})
                    analytic_id = self._extract_cost_center_id(parsed_data or {})
                    fallback_analytic, fallback_note = self._match_analytic_account(
                        move.company_id, hints, analytic_id=analytic_id,
                    )
                if fallback_analytic:
                    invoice_line.with_context(bo_sa_skip_change_log=True).write({
                        'analytic_distribution': self._analytic_distribution_for(
                            fallback_analytic,
                        ),
                    })
        if fallback_note:
            move.message_post(
                body=_('PO had no cost center; used email match: %s') % fallback_note,
                subtype_xmlid='mail.mt_note',
            )
        purchase_order.message_post(
            body=_(
                'Vendor bill <a href="#" data-oe-model="account.move" '
                'data-oe-id="%(id)s">%(name)s</a> created for this purchase '
                'order. Cost centers / analytic distribution from the PO '
                'lines were kept when present.'
            ) % {'id': move.id, 'name': move.name},
            subtype_xmlid='mail.mt_note',
        )

    def _build_auditor_payload(self, move, parsed_data):
        Change = self.env['bo.supplier.automation.move.change'].sudo()
        changes = Change.search([
            '|',
            ('move_id', '=', move.id),
            '&',
            ('partner_id', '=', move.partner_id.id),
            ('company_id', '=', move.company_id.id),
        ], limit=80, order='date desc, id desc')
        lines = []
        for line in move.invoice_line_ids.filtered(lambda rec: not rec.display_type):
            lines.append({
                'id': line.id,
                'name': line.name,
                'product': line.product_id.display_name,
                'quantity': line.quantity,
                'price_unit': line.price_unit,
                'taxes': line.tax_ids.mapped('name'),
                'account': line.account_id.display_name,
                'account_code': line.account_id.code or '',
                'analytic_distribution': (
                    line.analytic_distribution
                    if 'analytic_distribution' in line._fields else {}
                ),
            })
        _taxes, catalog = self._get_purchase_tax_catalog(move.company_id)
        return {
            'extracted': {
                'supplier_vat': parsed_data.get('supplier_vat'),
                'supplier_name': parsed_data.get('supplier_name'),
                'invoice_ref': parsed_data.get('invoice_ref'),
                'invoice_date': str(parsed_data.get('invoice_date') or ''),
                'amount_total': parsed_data.get('amount_total'),
                'document_kind': parsed_data.get('document_kind'),
                'currency_code': parsed_data.get('currency_code'),
                'fiscal_analysis': parsed_data.get('fiscal_analysis'),
                'lines': parsed_data.get('lines') or [],
            },
            'odoo_bill': {
                'id': move.id,
                'name': move.name,
                'partner': move.partner_id.display_name,
                'partner_vat': move.partner_id.vat,
                'partner_country': move.partner_id.country_id.code or '',
                'company': move.company_id.display_name,
                'company_country': move.company_id.country_id.code or '',
                'ref': move.ref,
                'invoice_date': str(move.invoice_date or ''),
                'journal': move.journal_id.display_name,
                'currency': move.currency_id.name,
                'amount_total': move.amount_total,
                'state': move.state,
                'lines': lines,
            },
            'purchase_tax_catalog': catalog,
            'accountant_change_log': [{
                'id': change.id,
                'date': str(change.date),
                'user': change.user_id.display_name,
                'section': change.section,
                'field': change.field_label or change.field_name,
                'old_value': change.old_value,
                'new_value': change.new_value,
                'move': change.move_id.display_name,
                'same_bill': change.move_id.id == move.id,
            } for change in changes],
        }

    def _run_auditor_review(self, move, parsed_data):
        payload = self._build_auditor_payload(move, parsed_data)
        prompt_template = get_gemini_auditor_prompt(self.env)
        payload_json = json.dumps(payload, ensure_ascii=False, default=str)
        if '%(payload)s' in prompt_template:
            prompt = prompt_template % {'payload': payload_json}
        else:
            prompt = '%s\n\n%s' % (prompt_template, payload_json)
        data = self._gemini_generate(
            parts=[{'text': prompt}],
            system_instruction=get_gemini_auditor_system_instruction(self.env),
            call_type='auditor',
            request_summary=_('Auditor review for bill %s') % (move.name or move.id),
        )
        if not data:
            return False
        parsed = parse_auditor_response(data)
        notes = parsed.get('notas') or ''
        if parsed.get('ajustes_sugeridos'):
            notes = '%s\n\n%s\n%s' % (
                notes,
                _('Suggested adjustments:'),
                '\n'.join('- %s' % item for item in parsed['ajustes_sugeridos']),
            )
        Change = self.env['bo.supplier.automation.move.change'].sudo()
        review_notes = []
        for item in parsed.get('cambios_a_revisar') or []:
            change = Change.browse(int(item.get('id') or 0))
            motivo = item.get('motivo') or _('Flagged by auditor.')
            if change.exists():
                change.write({
                    'auditor_flag': True,
                    'auditor_comment': motivo,
                })
                review_notes.append(
                    _('Review change log #%s (%s): %s') % (
                        change.id,
                        change.display_name,
                        motivo,
                    )
                )
            else:
                review_notes.append(
                    _('Auditor referenced unknown change id %s: %s') % (
                        item.get('id'), motivo,
                    )
                )
        if review_notes:
            notes = '%s\n\n%s' % (notes, '\n'.join(review_notes))
        result = parsed.get('resultado') or 'ok'
        vals = {
            'auditor_review_state': result,
            'auditor_notes': notes,
            'auditor_reviewed_at': fields.Datetime.now(),
        }
        if result in ('observaciones', 'error') and move.state != 'manual_review':
            vals['state'] = 'manual_review'
        move.with_context(bo_sa_skip_change_log=True).write(vals)
        move.message_post(
            body=_('Auditor review (%s):<br/>%s') % (
                result,
                notes.replace('\n', '<br/>') if notes else _('No observations.'),
            ),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def process(self):
        self.mail_log.ensure_one()
        attachments = self._get_valid_attachments()
        if not attachments:
            return self._fail(
                'bo_supplier_automation.fail_reason_no_attachments',
                _(
                    'No valid attachments (.pdf, .xml, .zip, image, '
                    '.txt, .doc, .docx) were found.'
                ),
            )

        zip_visuals = self._extract_pdfs_from_zip_attachments(
            attachments, post_chatter=True,
        )
        attachments = self._get_valid_attachments()
        intake = self._resolve_document_intake(
            attachments, zip_visuals=zip_visuals,
        )
        xml_content = intake.get('xml_content')

        parsed_data = None
        if intake['kind'] == 'xml':
            try:
                parsed_data = self.parse_xml_invoice(intake['xml_content'])
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_invalid_xml',
                    str(exc),
                )
            if intake['origin'] == 'zip_xml':
                self.mail_log.message_post(
                    body=_(
                        'ZIP has no PDF. Invoice data was taken from the XML '
                        'inside the ZIP.'
                    ),
                    subtype_xmlid='mail.mt_note',
                )
        elif intake['kind'] in ('pdf', 'image', 'text'):
            used_pdf = intake['pdf']
            try:
                if intake['origin'] == 'zip_pdf':
                    body = _(
                        'ZIP contains PDF(s). Evaluating <b>%s</b> with Gemini. '
                        'XML inside the ZIP was ignored.'
                    ) % used_pdf.name
                elif intake['origin'] == 'zip_image':
                    body = _(
                        'ZIP contains image(s). Evaluating <b>%s</b> with Gemini. '
                        'XML inside the ZIP was ignored.'
                    ) % used_pdf.name
                elif intake['kind'] == 'image':
                    body = _('Evaluating image with Gemini: <b>%s</b>') % used_pdf.name
                elif intake['kind'] == 'text':
                    body = _(
                        'Evaluating Word/TXT document with Gemini: <b>%s</b>'
                    ) % used_pdf.name
                else:
                    body = _('Evaluating PDF with Gemini: <b>%s</b>') % used_pdf.name
                self.mail_log.message_post(
                    body=body,
                    attachment_ids=used_pdf.ids,
                    subtype_xmlid='mail.mt_note',
                )
                parsed_data = self._call_gemini_api(used_pdf)
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    str(exc),
                )
            if not parsed_data:
                return False
            if not self._resolve_customer_company(parsed_data):
                xml_fallback = (
                    self._extract_xml_from_zip_attachments(attachments)
                    or self._extract_xml_from_loose_attachments(attachments)
                )
                if xml_fallback:
                    try:
                        xml_parsed = self.parse_xml_invoice(xml_fallback)
                    except UserError:
                        xml_parsed = None
                    if xml_parsed:
                        self._fill_empty_header_from_xml(parsed_data, xml_parsed)
                        if self._resolve_customer_company(parsed_data):
                            self.mail_log.message_post(
                                body=_(
                                    'Gemini did not identify the receiver company. '
                                    'NIT and name were completed from the UBL Invoice '
                                    'embedded in the ZIP XML.'
                                ),
                                subtype_xmlid='mail.mt_note',
                            )
        else:
            return self._fail(
                'bo_supplier_automation.fail_reason_no_attachments',
                _('No XML, PDF or image attachment found (including files inside ZIP).'),
            )

        self._classify_document_kind(parsed_data)

        customer_company = self._resolve_customer_company(parsed_data)
        if not customer_company:
            return self._fail(
                'bo_supplier_automation.fail_reason_invalid_receiver_nit',
                _(
                    'Receiver company was not found by forced company, '
                    'email "Empresa:" (%(email)s), NIT (%(vat)s) '
                    'nor by name (%(name)s). Set "Forzar empresa" on the mail '
                    'log and reprocess if needed.'
                ) % {
                    'email': (
                        ', '.join(self._extract_email_company_hints())
                        or parsed_data.get('routing_company')
                        or '-'
                    ),
                    'vat': parsed_data.get('customer_vat') or '-',
                    'name': parsed_data.get('customer_name') or '-',
                },
            )
        company_match = parsed_data.get('_company_match') or {}
        if company_match.get('field') in ('force_company', 'email_empresa'):
            self.mail_log.message_post(
                body=_(
                    'Company routing override: <b>%(field)s</b> → '
                    '<b>%(company)s</b> (document receiver ignored: '
                    'NIT=%(vat)s / name=%(name)s).'
                ) % {
                    'field': company_match.get('field_label') or company_match.get('field'),
                    'company': customer_company.display_name,
                    'vat': parsed_data.get('customer_vat') or '-',
                    'name': parsed_data.get('customer_name') or '-',
                },
                subtype_xmlid='mail.mt_note',
            )

        supplier_company = self._find_company_by_vat(parsed_data.get('supplier_vat'))
        target_company = customer_company
        if supplier_company and supplier_company != customer_company:
            target_company = customer_company

        self.company_env = self.env(context=dict(
            self.env.context,
            allowed_company_ids=target_company.ids,
        ))

        if self._is_duplicate(target_company, parsed_data):
            return self._fail(
                'bo_supplier_automation.fail_reason_duplicate',
                _('Duplicate document for company %s.') % target_company.name,
            )

        if not self._validate_purchase_order_context(parsed_data, target_company):
            return False

        partner, supplier_match = self._find_supplier_partner(
            target_company,
            vat=parsed_data.get('supplier_vat') or '',
            supplier_name=parsed_data.get('supplier_name') or '',
        )
        if self.mail_log.purchase_order_id:
            partner = self.mail_log.purchase_order_id.partner_id
            supplier_match = {
                'field': 'purchase_order',
                'field_label': _('Purchase order vendor'),
                'document_value': self.mail_log.purchase_order_id.name,
                'odoo_value': partner.display_name,
                'partner_id': partner.id,
                'partner_name': partner.display_name,
                'reason': _(
                    'Assigned from purchase order %(po)s vendor %(partner)s '
                    '(portal/email linked to this PO; document/name matching '
                    'was overridden).'
                ) % {
                    'po': self.mail_log.purchase_order_id.name,
                    'partner': partner.display_name,
                },
            }
        if not partner:
            return self._fail(
                'bo_supplier_automation.fail_reason_supplier_not_found',
                _(
                    'Supplier not found (document number=%(vat)s, name=%(name)s). '
                    'Matching uses document number first, then name '
                    '(email is ignored). Create the vendor in Contacts and '
                    'reprocess.'
                ) % {
                    'vat': parsed_data.get('supplier_vat') or '-',
                    'name': parsed_data.get('supplier_name') or '-',
                },
            )
        parsed_data['_supplier_match'] = supplier_match
        parsed_data['_resolved_partner'] = partner
        self._log_supplier_assignment(partner, supplier_match, parsed_data)
        match_trace = self._format_matching_trace_html(parsed_data)
        if match_trace:
            self.mail_log.message_post(
                body=_('Matching trace:<br/>%s') % match_trace,
                subtype_xmlid='mail.mt_note',
            )
        currency, currency_error = self._resolve_currency(
            target_company, parsed_data, partner=partner,
        )
        if currency_error:
            return self._fail(
                'bo_supplier_automation.fail_reason_unsupported_currency',
                currency_error,
            )
        parsed_data['currency_id'] = currency.id
        parsed_data['currency_code'] = currency.name
        if parsed_data.get('document_type') == 'xml':
            try:
                reviewed = self._call_gemini_tax_review(
                    target_company, parsed_data, partner=partner,
                )
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    str(exc),
                )
            if reviewed is None:
                return False
            parsed_data = reviewed
        elif (
            parsed_data.get('document_type') == 'pdf'
            and (
                parsed_data.get('missing_taxes')
                or not parsed_data.get('taxes_complete', True)
            )
        ):
            try:
                reviewed = self._call_gemini_tax_review(
                    target_company, parsed_data, partner=partner,
                )
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    str(exc),
                )
            if reviewed is None:
                return False
            parsed_data = reviewed

        product_param = self._get_param('bo_supplier_automation.default_product_id')
        default_product = self.env['product.product'].sudo().browse(
            int(product_param) if product_param else 0
        )
        if not default_product.exists():
            default_product = self.env['product.product']

        missing_taxes, _line_taxes = self._collect_missing_and_line_taxes(
            target_company, partner, parsed_data, default_product,
        )
        if missing_taxes:
            parsed_data['fiscal_analysis'] = (
                self._merge_fiscal_analysis_with_missing_taxes(
                    parsed_data, missing_taxes,
                )
            )
            if is_require_matched_taxes(self.env):
                return self._fail_missing_taxes(
                    missing_taxes,
                    analysis=parsed_data.get('fiscal_analysis') or '',
                )

        # Every vendor bill created from the supplier automation log starts in
        # pending manual review (email, portal, factura or cuenta de cobro).
        manual_review = True
        chatter_msg = None
        if missing_taxes:
            chatter_msg = _(
                'Gemini indicó impuestos de compra no encontrados en Odoo. '
                'La factura se creó sin esos impuestos; revísela y asígnelos '
                'manualmente. Detalle en Análisis fiscal.'
            )
        elif self.mail_log.source == 'portal':
            chatter_msg = _(
                'Document uploaded from the supplier portal. '
                'Pending manual review.'
            )
        elif parsed_data.get('document_kind') == 'support_document':
            chatter_msg = _(
                'Support document / fee account (cuenta de cobro) received. '
                'Pending manual review.'
            )
        elif self._is_expired_document(parsed_data.get('invoice_date')):
            chatter_msg = _(
                'Document with a date prior to the current month. '
                'Pending manual review.'
            )
        else:
            chatter_msg = _(
                'Document received via Supplier Automation. '
                'Pending manual review.'
            )

        try:
            move = self._create_vendor_bill(
                target_company,
                parsed_data,
                manual_review=manual_review,
                chatter_msg=chatter_msg,
            )
            self._attach_source_documents_to_move(
                move,
                attachments,
                preferred_document=intake.get('pdf'),
            )
            self._link_bill_to_purchase_order(
                move,
                line_taxes=parsed_data.get('_line_taxes'),
                parsed_data=parsed_data,
            )
        except Exception as exc:
            _logger.exception('Error creating vendor bill from mail log %s', self.mail_log.id)
            return self._fail(
                'bo_supplier_automation.fail_reason_gemini_error',
                str(exc),
            )

        dian_ack_state = 'not_applicable'
        jorels_service = BoSupplierAutomationJorelsService(self.env)
        if jorels_service.is_enabled() and self._should_send_dian_ack(parsed_data):
            ack_status = jorels_service.process_acknowledgment(
                move,
                parsed_data,
                xml_content=xml_content,
            )
            # Backward-compatible with older True/False return values.
            if ack_status is True:
                ack_status = 'success'
            elif ack_status is False:
                ack_status = 'failed'
            dian_ack_state = ack_status if ack_status in (
                'success', 'pending', 'failed',
            ) else 'failed'
            if dian_ack_state == 'failed' and move.state != 'manual_review':
                move.write({'state': 'manual_review'})
                move.message_post(
                    body=_(
                        'DIAN acknowledgment failed. '
                        'Document pending manual review.'
                    ),
                    subtype_xmlid='mail.mt_note',
                )
        elif jorels_service.is_enabled():
            dian_ack_state = 'skipped'
            move.with_context(bo_sa_skip_change_log=True).write({
                'dian_ack_state': 'skipped',
            })
            move.message_post(
                body=_(
                    'DIAN acknowledgment skipped: only Colombian electronic '
                    'invoices with CUFE receive the first RADIAN event '
                    '(030 receipt acknowledgment). Support documents, fee '
                    'invoices (cuentas de cobro) and foreign invoices are '
                    'excluded. Events 032/033 are never created automatically.'
                ),
                subtype_xmlid='mail.mt_note',
            )

        if is_auditor_enabled(self.env):
            try:
                self._run_auditor_review(move, parsed_data)
            except UserError as exc:
                move.with_context(bo_sa_skip_change_log=True).write({
                    'state': 'manual_review',
                    'auditor_review_state': 'error',
                    'auditor_notes': str(exc),
                    'auditor_reviewed_at': fields.Datetime.now(),
                })
                self.mail_log.write({
                    'auditor_review_state': 'error',
                    'auditor_notes': str(exc),
                })

        self.mail_log.write({
            'state': 'processed',
            'company_id': target_company.id,
            'invoice_id': move.id,
            'document_kind': parsed_data.get('document_kind') or False,
            'fiscal_analysis': parsed_data.get('fiscal_analysis') or False,
            'fail_reason_id': False,
            'fail_description': False,
            'processing_finished': fields.Datetime.now(),
            'dian_ack_state': dian_ack_state,
            'auditor_review_state': move.auditor_review_state,
            'auditor_notes': move.auditor_notes,
        })
        self.mail_log.message_post(
            body=_('Vendor bill <a href="#" data-oe-model="account.move" '
                   'data-oe-id="%s">%s</a> created successfully.')
            % (move.id, move.name),
        )
        return True
