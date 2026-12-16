# -*- coding: utf-8 -*-

import base64
import json
import logging
import re
import zipfile
from datetime import date
from io import BytesIO

import requests
from lxml import etree

from odoo import _, fields
from odoo.exceptions import UserError

from .bo_supplier_automation_jorels import BoSupplierAutomationJorelsService
from .gemini_utils import (
    get_gemini_extraction_prompt,
    get_gemini_system_instruction,
    normalize_document_kind,
    normalize_invoice_lines,
    parse_gemini_pdf_response,
    resolve_gemini_model,
)

_logger = logging.getLogger(__name__)

VALID_EXTENSIONS = ('.pdf', '.xml', '.zip')
VALID_MIMETYPES = (
    'application/pdf',
    'application/xml',
    'text/xml',
    'application/zip',
    'application/x-zip-compressed',
)
UBL_NS = {
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
}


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

    def _fail(self, xmlid, description):
        reason = self._get_fail_reason(xmlid)
        self.mail_log.write({
            'state': 'failed',
            'fail_reason_id': reason.id if reason else False,
            'fail_description': description,
            'processing_finished': fields.Datetime.now(),
        })
        return False

    def _normalize_vat(self, vat):
        if not vat:
            return ''
        return re.sub(r'[^0-9]', '', str(vat))

    def _find_company_by_vat(self, vat):
        normalized = self._normalize_vat(vat)
        if not normalized:
            return self.env['res.company']
        companies = self.env['res.company'].sudo().search([])
        for company in companies:
            if self._normalize_vat(company.vat) == normalized:
                return company
        synonym = self.env['bo.supplier.automation.company.synonym'].sudo().search([
            ('vat', 'ilike', normalized),
            ('active', '=', True),
        ], limit=1)
        if synonym:
            return synonym.company_id
        return self.env['res.company']

    def _is_valid_attachment(self, attachment):
        name = (attachment.name or '').strip().lower()
        if name.endswith(VALID_EXTENSIONS):
            return True
        mimetype = (attachment.mimetype or '').lower()
        return mimetype in VALID_MIMETYPES

    def _get_valid_attachments(self):
        self.mail_log._sync_attachments_from_mail()
        attachments = self.mail_log.attachment_ids
        return attachments.filtered(self._is_valid_attachment)

    def _extract_xml_from_attachments(self, attachments):
        xml_attachments = attachments.filtered(
            lambda att: att.name and att.name.lower().endswith('.xml')
        )
        if xml_attachments:
            return base64.b64decode(xml_attachments[0].datas)
        zip_attachments = attachments.filtered(
            lambda att: att.name and att.name.lower().endswith('.zip')
        )
        for zatt in zip_attachments:
            raw = base64.b64decode(zatt.datas)
            with zipfile.ZipFile(BytesIO(raw)) as zf:
                for name in zf.namelist():
                    if name.lower().endswith('.xml'):
                        return zf.read(name)
        return None

    def _get_pdf_attachments(self, attachments):
        return attachments.filtered(
            lambda att: (
                (att.name or '').strip().lower().endswith('.pdf')
                or (att.mimetype or '').lower() == 'application/pdf'
            )
        )

    def _get_source_document_attachments(self, attachments):
        """PDF/ZIP from the email that should be stored on the vendor bill."""
        return attachments.filtered(
            lambda att: (
                (att.name or '').strip().lower().endswith(('.pdf', '.zip'))
                or (att.mimetype or '').lower() in (
                    'application/pdf',
                    'application/zip',
                    'application/x-zip-compressed',
                )
            )
        )

    def _attach_source_documents_to_move(self, move, attachments):
        """Copy email PDF/ZIP (fallback XML) onto the created vendor bill."""
        source_docs = self._get_source_document_attachments(attachments)
        if not source_docs:
            source_docs = attachments.filtered(
                lambda att: (
                    (att.name or '').strip().lower().endswith('.xml')
                    or 'xml' in ((att.mimetype or '').lower())
                )
            )
        if not source_docs:
            return self.env['ir.attachment']

        copied = self.env['ir.attachment']
        for attachment in source_docs:
            copied |= attachment.copy({
                'res_model': 'account.move',
                'res_id': move.id,
            })
        move.message_post(
            body=_('Source document(s) from the supplier email were attached.'),
            attachment_ids=copied.ids,
            subtype_xmlid='mail.mt_note',
        )
        return copied

    def parse_xml_invoice(self, xml_content):
        try:
            root = etree.fromstring(xml_content)
        except etree.XMLSyntaxError as exc:
            raise UserError(_('Invalid XML structure: %s') % exc) from exc

        supplier_vat = ''
        customer_vat = ''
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
        ref_nodes = root.xpath('//cbc:ID/text()', namespaces=UBL_NS)
        date_nodes = root.xpath('//cbc:IssueDate/text()', namespaces=UBL_NS)
        cufe_nodes = root.xpath(
            '//*[local-name()="UUID"]/text() | //cbc:UUID/text()',
            namespaces=UBL_NS,
        )
        total_nodes = root.xpath(
            '//cac:LegalMonetaryTotal/cbc:PayableAmount/text()',
            namespaces=UBL_NS,
        )

        if supplier_nodes:
            supplier_vat = supplier_nodes[0]
        if customer_nodes:
            customer_vat = customer_nodes[0]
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

        raw_lines = self._parse_xml_invoice_lines(root)
        return {
            'supplier_vat': supplier_vat,
            'customer_vat': customer_vat,
            'invoice_ref': invoice_ref,
            'invoice_date': invoice_date,
            'cufe': cufe,
            'amount_total': amount_total,
            'lines': normalize_invoice_lines(raw_lines, amount_total=amount_total),
            'document_type': 'xml',
            'document_kind': 'invoice',
            'document_kind_label': 'factura',
        }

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
            lines.append({
                'descripcion': name,
                'codigo': code,
                'cantidad': quantity or 1.0,
                'precio_unitario': price_unit,
                'subtotal': subtotal,
            })
        return lines

    def _call_gemini_api(self, pdf_attachment):
        api_key = self._get_param('bo_supplier_automation.gemini_api_key')
        model = resolve_gemini_model(
            self._get_param('bo_supplier_automation.gemini_model'),
        )
        if not api_key:
            raise UserError(_('Gemini API Key is not configured.'))

        pdf_bytes = base64.b64decode(pdf_attachment.datas)
        pdf_b64 = base64.b64encode(pdf_bytes).decode()
        url = (
            'https://generativelanguage.googleapis.com/v1beta/models/'
            '%s:generateContent?key=%s' % (model, api_key)
        )
        prompt = get_gemini_extraction_prompt(self.env)
        system_instruction = get_gemini_system_instruction(self.env)
        payload = {
            'systemInstruction': {
                'parts': [{'text': system_instruction}],
            },
            'contents': [{
                'parts': [
                    {'text': prompt},
                    {
                        'inline_data': {
                            'mime_type': 'application/pdf',
                            'data': pdf_b64,
                        },
                    },
                ],
            }],
            'generationConfig': {
                'responseMimeType': 'application/json',
            },
        }
        response = requests.post(url, json=payload, timeout=120)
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
                    parts = candidates[0].get('content', {}).get('parts', [])
                    if parts:
                        response_text = parts[0].get('text', response_text)
        except (ValueError, KeyError, TypeError):
            pass

        self.env['bo.supplier.automation.gemini.api.log'].sudo().create({
            'mail_log_id': self.mail_log.id,
            'status_code': status_code,
            'tokens_used': tokens_used,
            'estimated_cost': estimated_cost,
            'request_summary': _('PDF extraction for %s') % pdf_attachment.name,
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
            data = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise UserError(_('Gemini returned invalid JSON: %s') % exc) from exc

        return parse_gemini_pdf_response(data)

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
        normalized = self._normalize_vat(vat)
        partner = self.env['res.partner'].sudo().search([
            ('vat', 'ilike', normalized),
            ('company_id', 'in', [False, company.id]),
        ], limit=1)
        if partner:
            return partner
        display_name = supplier_name or _('Supplier %s') % (vat or _('Unknown'))
        return self.env['res.partner'].sudo().create({
            'name': display_name,
            'vat': vat,
            'company_id': company.id,
            'supplier_rank': 1,
        })

    def _resolve_journal(self, company, parsed_data):
        """Pick purchase journal from AI/XML document kind."""
        document_kind = normalize_document_kind(
            parsed_data.get('document_kind') or parsed_data.get('document_kind_label'),
        )
        # XML electronic invoices are always treated as invoices
        if parsed_data.get('document_type') == 'xml':
            document_kind = 'invoice'
        parsed_data['document_kind'] = document_kind

        invoice_param = self._get_param('bo_supplier_automation.invoice_journal_id')
        support_param = self._get_param('bo_supplier_automation.default_journal_id')
        Journal = self.env['account.journal'].sudo()

        invoice_journal = Journal.browse(int(invoice_param) if invoice_param else 0)
        support_journal = Journal.browse(int(support_param) if support_param else 0)

        if document_kind == 'invoice':
            journal = invoice_journal or support_journal
        else:
            journal = support_journal or invoice_journal

        if not journal:
            journal = Journal.search([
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

    def _product_from_sellerinfo(self, seller):
        if seller.product_id:
            return seller.product_id
        if seller.product_tmpl_id:
            return seller.product_tmpl_id.product_variant_id
        return self.env['product.product']

    def _match_supplier_product(self, partner, company, name='', code=''):
        """Match invoice line text/code to product.supplierinfo of the vendor."""
        SellerInfo = self.env['product.supplierinfo'].sudo()
        commercial = partner.commercial_partner_id
        sellers = SellerInfo.search([
            ('partner_id', 'child_of', commercial.id),
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id),
        ])
        if not sellers:
            return self.env['product.product']

        norm_code = self._normalize_match_text(code)
        norm_name = self._normalize_match_text(name)

        if norm_code:
            for seller in sellers:
                if self._normalize_match_text(seller.product_code) == norm_code:
                    product = self._product_from_sellerinfo(seller)
                    if product:
                        return product

        if norm_name:
            for seller in sellers:
                vendor_name = self._normalize_match_text(seller.product_name)
                if vendor_name and vendor_name == norm_name:
                    product = self._product_from_sellerinfo(seller)
                    if product:
                        return product

            best_seller = False
            best_len = 0
            for seller in sellers:
                vendor_name = self._normalize_match_text(seller.product_name)
                if not vendor_name or len(vendor_name) < 3:
                    continue
                if vendor_name in norm_name or norm_name in vendor_name:
                    if len(vendor_name) > best_len:
                        best_seller = seller
                        best_len = len(vendor_name)
            if best_seller:
                product = self._product_from_sellerinfo(best_seller)
                if product:
                    return product

            for seller in sellers:
                product = self._product_from_sellerinfo(seller)
                if not product:
                    continue
                if norm_code and self._normalize_match_text(product.default_code) == norm_code:
                    return product
                product_name = self._normalize_match_text(product.name)
                if product_name and (
                    product_name == norm_name
                    or (
                        len(product_name) >= 3
                        and (product_name in norm_name or norm_name in product_name)
                    )
                ):
                    return product

        return self.env['product.product']

    def _prepare_invoice_line_vals(self, partner, company, parsed_data, default_product):
        """Build invoice lines, linking Odoo products via vendor pricelist names."""
        amount_total = parsed_data.get('amount_total') or 0.0
        raw_lines = parsed_data.get('lines') or []
        lines = normalize_invoice_lines(raw_lines, amount_total=amount_total)
        line_vals = []
        matched_names = []

        for line in lines:
            line_name = line.get('name') or _('Supplier document')
            matched = self._match_supplier_product(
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
            elif product:
                vals['product_id'] = product.id
                if not line.get('name'):
                    vals['name'] = product.name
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
            line_vals.append((0, 0, fallback))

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

        partner = self._get_or_create_partner(
            parsed_data.get('supplier_vat'),
            company,
            supplier_name=parsed_data.get('supplier_name'),
        )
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
        }
        move = self.env['account.move'].sudo().with_company(company).create(move_vals)

        kind_label = {
            'invoice': _('Invoice (factura)'),
            'support_document': _('Support document (documento soporte / cuenta de cobro)'),
        }.get(document_kind, document_kind)
        journal_name = journal.display_name if journal else _('N/A')
        classification_msg = _(
            'Document classified as <b>%(kind)s</b>. '
            'Journal applied: <b>%(journal)s</b>.'
        ) % {'kind': kind_label, 'journal': journal_name}
        if matched_names:
            classification_msg = '%s<br/>%s' % (
                classification_msg,
                _('Matched Odoo product(s): %s') % ', '.join(matched_names),
            )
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

    def process(self):
        self.mail_log.ensure_one()
        attachments = self._get_valid_attachments()
        if not attachments:
            return self._fail(
                'bo_supplier_automation.fail_reason_no_attachments',
                _('No valid attachments (.pdf, .xml, .zip) were found.'),
            )

        parsed_data = None
        xml_content = self._extract_xml_from_attachments(attachments)
        if xml_content:
            try:
                parsed_data = self.parse_xml_invoice(xml_content)
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_invalid_xml',
                    str(exc),
                )
        else:
            pdf_attachments = self._get_pdf_attachments(attachments)
            if not pdf_attachments:
                return self._fail(
                    'bo_supplier_automation.fail_reason_no_attachments',
                    _('No XML or PDF attachment found.'),
                )
            try:
                parsed_data = self._call_gemini_api(pdf_attachments[0])
            except UserError as exc:
                return self._fail(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    str(exc),
                )
            if not parsed_data:
                return False

        customer_company = self._find_company_by_vat(parsed_data.get('customer_vat'))
        if not customer_company:
            return self._fail(
                'bo_supplier_automation.fail_reason_invalid_receiver_nit',
                _('Receiver NIT does not belong to any company in the group: %s')
                % parsed_data.get('customer_vat'),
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

        manual_review = self._is_expired_document(parsed_data.get('invoice_date'))
        chatter_msg = None
        if manual_review:
            chatter_msg = _(
                'Document with a date prior to the current month. '
                'Pending manual review.'
            )

        try:
            move = self._create_vendor_bill(
                target_company,
                parsed_data,
                manual_review=manual_review,
                chatter_msg=chatter_msg,
            )
            self._attach_source_documents_to_move(move, attachments)
        except Exception as exc:
            _logger.exception('Error creating vendor bill from mail log %s', self.mail_log.id)
            return self._fail(
                'bo_supplier_automation.fail_reason_gemini_error',
                str(exc),
            )

        dian_ack_state = 'not_applicable'
        jorels_service = BoSupplierAutomationJorelsService(self.env)
        if jorels_service.is_enabled() and parsed_data.get('document_type') == 'xml':
            dian_ack_state = 'pending'
            ack_ok = jorels_service.process_acknowledgment(
                move,
                parsed_data,
                xml_content=xml_content,
            )
            dian_ack_state = 'success' if ack_ok else 'failed'
            if not ack_ok and move.state != 'manual_review':
                move.write({'state': 'manual_review'})
                move.message_post(
                    body=_(
                        'DIAN acknowledgment failed. '
                        'Document pending manual review.'
                    ),
                    subtype_xmlid='mail.mt_note',
                )
        elif jorels_service.is_enabled() and parsed_data.get('cufe'):
            dian_ack_state = 'skipped'

        self.mail_log.write({
            'state': 'processed',
            'company_id': target_company.id,
            'invoice_id': move.id,
            'document_kind': parsed_data.get('document_kind') or False,
            'fail_reason_id': False,
            'fail_description': False,
            'processing_finished': fields.Datetime.now(),
            'dian_ack_state': dian_ack_state,
        })
        self.mail_log.message_post(
            body=_('Vendor bill <a href="#" data-oe-model="account.move" '
                   'data-oe-id="%s">%s</a> created successfully.')
            % (move.id, move.name),
        )
        return True
