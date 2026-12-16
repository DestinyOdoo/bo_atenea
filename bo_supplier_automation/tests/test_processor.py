# -*- coding: utf-8 -*-

import base64
import re
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

SAMPLE_UBL_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>FV-TEST-001</cbc:ID>
    <cbc:IssueDate>2026-05-15</cbc:IssueDate>
    <cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode>
    <cbc:DocumentCurrencyCode>COP</cbc:DocumentCurrencyCode>
    <cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>
    <cac:AccountingSupplierParty>
        <cac:Party>
            <cac:PartyTaxScheme>
                <cbc:CompanyID>900123456</cbc:CompanyID>
            </cac:PartyTaxScheme>
        </cac:Party>
    </cac:AccountingSupplierParty>
    <cac:AccountingCustomerParty>
        <cac:Party>
            <cac:PartyTaxScheme>
                <cbc:CompanyID>901000111</cbc:CompanyID>
            </cac:PartyTaxScheme>
        </cac:Party>
    </cac:AccountingCustomerParty>
    <cac:InvoiceLine>
        <cbc:InvoicedQuantity>2</cbc:InvoicedQuantity>
        <cbc:LineExtensionAmount>150000.00</cbc:LineExtensionAmount>
        <cac:Item>
            <cbc:Description>Servicio de hosting cloud</cbc:Description>
            <cac:SellersItemIdentification>
                <cbc:ID>HOST-01</cbc:ID>
            </cac:SellersItemIdentification>
        </cac:Item>
        <cac:Price>
            <cbc:PriceAmount>75000.00</cbc:PriceAmount>
        </cac:Price>
    </cac:InvoiceLine>
    <cac:LegalMonetaryTotal>
        <cbc:PayableAmount>150000.00</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>
</Invoice>
"""


@tagged('post_install', '-at_install', 'bo_supplier_automation')
class TestBoSupplierAutomationProcessor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({'vat': '901000111'})
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack',
            'False',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.async_enabled',
            'False',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.require_purchase_order',
            'False',
        )
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', cls.company.id),
        ], limit=1)
        if cls.journal:
            cls.company.write({
                'supplier_automation_invoice_journal_id': cls.journal.id,
                'supplier_automation_support_journal_id': cls.journal.id,
            })
            cls.env['ir.config_parameter'].sudo().set_param(
                'bo_supplier_automation.default_journal_id',
                str(cls.journal.id),
            )
        # Sample UBL uses supplier NIT 900123456 — must exist (no auto-create).
        cls.sample_supplier = cls.env['res.partner'].create({
            'name': 'Proveedor Hosting',
            'vat': '900123456',
            'supplier_rank': 1,
            'email': 'proveedor@test.com',
        })

    def _create_mail_log_with_xml(self, xml_content=SAMPLE_UBL_XML):
        attachment = self.env['ir.attachment'].create({
            'name': 'invoice.xml',
            'type': 'binary',
            'datas': base64.b64encode(xml_content),
            'mimetype': 'application/xml',
        })
        return self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test Supplier Mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })

    def test_parse_xml_invoice_extracts_fields(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(SAMPLE_UBL_XML)
        self.assertEqual(parsed['invoice_ref'], 'FV-TEST-001')
        self.assertEqual(parsed['customer_vat'], '901000111')
        self.assertEqual(parsed['supplier_vat'], '900123456')
        self.assertEqual(parsed['cufe'], 'abc123-cufe-test-uuid')
        self.assertEqual(parsed['amount_total'], 150000.0)
        self.assertEqual(parsed['currency_code'], 'COP')
        self.assertEqual(parsed['document_kind'], 'invoice')
        self.assertEqual(len(parsed['lines']), 1)
        self.assertEqual(parsed['lines'][0]['name'], 'Servicio de hosting cloud')
        self.assertEqual(parsed['lines'][0]['code'], 'HOST-01')
        self.assertEqual(parsed['lines'][0]['quantity'], 2.0)
        self.assertEqual(parsed['lines'][0]['price_unit'], 75000.0)

    def test_parse_attached_document_unwraps_inner_invoice(self):
        envelope = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"'
            b' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"'
            b' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
            b'<cbc:ID>01</cbc:ID>'
            b'<cac:SenderParty><cac:Party><cac:PartyTaxScheme>'
            b'<cbc:CompanyID>900843898</cbc:CompanyID>'
            b'</cac:PartyTaxScheme></cac:Party></cac:SenderParty>'
            b'<cac:Attachment><cac:ExternalReference><cbc:Description><![CDATA['
            + SAMPLE_UBL_XML
            + b']]></cbc:Description></cac:ExternalReference></cac:Attachment>'
            b'</AttachedDocument>'
        )
        mail_log = self._create_mail_log_with_xml(envelope)
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(envelope)
        self.assertEqual(parsed['invoice_ref'], 'FV-TEST-001')
        self.assertEqual(parsed['customer_vat'], '901000111')
        self.assertEqual(parsed['supplier_vat'], '900123456')
        self.assertEqual(parsed['customer_name'], '')
        self.assertTrue(parsed['lines'])

    def test_fill_empty_header_from_embedded_zip_xml(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        attachment = self._create_zip_attachment([
            ('ad.pdf', b'%PDF-1.4 graphic'),
            ('ad.xml', (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"'
                b' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"'
                b' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
                b'<cbc:ID>01</cbc:ID>'
                b'<cac:Attachment><cac:ExternalReference><cbc:Description><![CDATA['
                + SAMPLE_UBL_XML
                + b']]></cbc:Description></cac:ExternalReference></cac:Attachment>'
                b'</AttachedDocument>'
            )),
        ])
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test ZIP PDF empty Gemini',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        empty_pdf_parse = {
            'customer_vat': '',
            'customer_name': '',
            'supplier_vat': '',
            'supplier_name': '',
            'invoice_ref': '',
            'invoice_date': False,
            'cufe': '',
            'amount_total': 0.0,
            'lines': [{'name': '', 'code': '', 'quantity': 1.0, 'price_unit': 0.0}],
            'document_type': 'pdf',
        }
        xml_content = processor._extract_xml_from_zip_attachments(mail_log.attachment_ids)
        xml_parsed = processor.parse_xml_invoice(xml_content)
        processor._fill_empty_header_from_xml(empty_pdf_parse, xml_parsed)
        self.assertEqual(empty_pdf_parse['customer_vat'], '901000111')
        self.assertEqual(empty_pdf_parse['supplier_vat'], '900123456')
        self.assertEqual(empty_pdf_parse['invoice_ref'], 'FV-TEST-001')
        company = processor._resolve_customer_company(empty_pdf_parse)
        self.assertEqual(company, self.company)

    def test_vendor_bill_matches_supplierinfo_product(self):
        partner = self.sample_supplier
        product = self.env['product.product'].create({
            'name': 'Hosting Odoo',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 1.0,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id,
            'product_name': 'Servicio de hosting cloud',
            'product_code': 'HOST-01',
            'price': 75000.0,
            'min_qty': 1.0,
            'delay': 1,
        })
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        invoice = mail_log.invoice_id
        self.assertTrue(invoice)
        product_lines = invoice.invoice_line_ids.filtered(lambda l: l.product_id)
        self.assertTrue(product_lines)
        self.assertEqual(product_lines[0].product_id, product)
        self.assertEqual(product_lines[0].quantity, 2.0)
        self.assertEqual(product_lines[0].price_unit, 75000.0)

    def test_unknown_xml_tax_creates_bill_with_advisory(self):
        xml_with_tax = SAMPLE_UBL_XML.replace(
            b'</cac:Price>\n    </cac:InvoiceLine>',
            b"""</cac:Price>
        <cac:TaxTotal>
            <cac:TaxSubtotal>
                <cbc:Percent>77.77</cbc:Percent>
                <cac:TaxCategory>
                    <cac:TaxScheme>
                        <cbc:Name>IMPUESTO_FALTANTE_XYZ</cbc:Name>
                    </cac:TaxScheme>
                </cac:TaxCategory>
            </cac:TaxSubtotal>
        </cac:TaxTotal>
    </cac:InvoiceLine>""",
        )
        mail_log = self._create_mail_log_with_xml(xml_with_tax)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertTrue(mail_log.invoice_id)
        self.assertIn(
            'IMPUESTO_FALTANTE_XYZ',
            mail_log.fiscal_analysis or mail_log.invoice_id.fiscal_analysis or '',
        )
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    def test_require_matched_taxes_blocks_bill_creation(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.require_matched_taxes',
            'True',
        )
        xml_with_tax = SAMPLE_UBL_XML.replace(
            b'</cac:Price>\n    </cac:InvoiceLine>',
            b"""</cac:Price>
        <cac:TaxTotal>
            <cac:TaxSubtotal>
                <cbc:Percent>77.77</cbc:Percent>
                <cac:TaxCategory>
                    <cac:TaxScheme>
                        <cbc:Name>IMPUESTO_FALTANTE_XYZ</cbc:Name>
                    </cac:TaxScheme>
                </cac:TaxCategory>
            </cac:TaxSubtotal>
        </cac:TaxTotal>
    </cac:InvoiceLine>""",
        )
        mail_log = self._create_mail_log_with_xml(xml_with_tax)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'failed')
        self.assertFalse(mail_log.invoice_id)
        reason = self.env.ref(
            'bo_supplier_automation.fail_reason_missing_taxes',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(mail_log.fail_reason_id, reason)
        self.assertIn('IMPUESTO_FALTANTE_XYZ', mail_log.fail_description or '')

    def test_filter_missing_taxes_existing_in_catalog(self):
        tax_name = '20% Retefuente Pagos Al Exterior Destiny CO SAS'
        tax = self.env['account.tax'].search([
            ('name', '=', tax_name),
            ('company_id', '=', self.company.id),
            ('type_tax_use', '=', 'purchase'),
        ], limit=1)
        if not tax:
            tax = self.env['account.tax'].create({
                'name': tax_name,
                'amount_type': 'percent',
                'amount': -20.0,
                'type_tax_use': 'purchase',
                'company_id': self.company.id,
            })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test false missing tax',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed_data = {
            'document_type': 'pdf',
            'taxes_complete': False,
            'missing_taxes': [{
                'name': tax_name,
                'amount': 20,
                'tipo': 'retencion_fuente',
                'motivo': 'No se encuentra en el catálogo con el nombre correcto.',
            }],
            'lines': [{
                'name': 'Software development services',
                'quantity': 1.0,
                'price_unit': 1000.0,
                'tax_requests': [],
            }],
            'amount_total': 1000.0,
        }
        missing, line_taxes = processor._collect_missing_and_line_taxes(
            self.company,
            self.env['res.partner'],
            parsed_data,
            self.env['product.product'],
        )
        self.assertFalse(missing)
        self.assertTrue(parsed_data['taxes_complete'])
        self.assertIn(tax, line_taxes[0])

    def test_collect_keeps_tax_requests_after_renormalize(self):
        """Lines that only carry tax_requests (PDF/Gemini internal format) must match."""
        tax = self.env['account.tax'].create({
            'name': 'IVA 19% (servicios) compra test keep',
            'amount_type': 'percent',
            'amount': 19.0,
            'type_tax_use': 'purchase',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test keep tax_requests',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed_data = {
            'document_type': 'pdf',
            'taxes_complete': True,
            'missing_taxes': [],
            'lines': [{
                'name': 'Consultoría',
                'quantity': 1.0,
                'price_unit': 1000.0,
                'tax_requests': [{
                    'id': tax.id,
                    'name': tax.name,
                    'amount': 19.0,
                    'tipo': 'iva',
                }],
            }],
            'amount_total': 1000.0,
        }
        missing, line_taxes = processor._collect_missing_and_line_taxes(
            self.company,
            self.env['res.partner'],
            parsed_data,
            self.env['product.product'],
        )
        self.assertFalse(missing, missing)
        self.assertIn(tax, line_taxes[0])
        line_vals, _names = processor._prepare_invoice_line_vals(
            self.env['res.partner'],
            self.company,
            parsed_data,
            self.env['product.product'],
        )
        self.assertEqual(line_vals[0][2]['tax_ids'], [(6, 0, [tax.id])])

    def test_filter_missing_taxes_gemini_descriptive_exterior_name(self):
        tax_name = '20% Retefuente Pagos Al Exterior Destiny CO SAS'
        tax = self.env['account.tax'].search([
            ('name', '=', tax_name),
            ('company_id', '=', self.company.id),
            ('type_tax_use', '=', 'purchase'),
        ], limit=1)
        if not tax:
            tax = self.env['account.tax'].create({
                'name': tax_name,
                'amount_type': 'percent',
                'amount': -20.0,
                'type_tax_use': 'purchase',
                'company_id': self.company.id,
            })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test descriptive missing tax',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        gemini_name = (
            'Retención en la fuente por pagos al exterior - Licenciamiento y '
            'Servicios de Computación en la nube (Art. 408 ET) 20%'
        )
        parsed_data = {
            'document_type': 'pdf',
            'taxes_complete': False,
            'missing_taxes': [{
                'name': gemini_name,
                'amount': -20.0,
                'tipo': 'no_residente',
                'motivo': 'Impuesto no mapeado en el catálogo.',
            }],
            'lines': [{
                'name': 'Cloud hosting SaaS',
                'quantity': 1.0,
                'price_unit': 500.0,
                'tax_requests': [],
            }],
            'amount_total': 500.0,
        }
        missing, line_taxes = processor._collect_missing_and_line_taxes(
            self.company,
            self.env['res.partner'],
            parsed_data,
            self.env['product.product'],
        )
        self.assertFalse(missing, missing)
        self.assertIn(tax, line_taxes[0])

    def test_match_tax_amount_negative_retention(self):
        tax = self.env['account.tax'].create({
            'name': 'Rete exterior test art 408',
            'amount_type': 'percent',
            'amount': -20.0,
            'type_tax_use': 'purchase',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test tax amount match',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        matched, unmatched = processor._match_tax_requests(self.company, [{
            'name': tax.name,
            'amount': 20,
            'tipo': 'retencion_fuente',
        }])
        self.assertIn(tax, matched)
        self.assertFalse(unmatched)

    def test_vendor_bill_matches_supplierinfo_product_name_only(self):
        partner = self.sample_supplier
        product = self.env['product.product'].create({
            'name': 'Hosting Odoo Interno',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 1.0,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id,
            'product_name': 'Servicio de hosting cloud',
            'price': 75000.0,
            'min_qty': 1.0,
            'delay': 1,
        })
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        invoice = mail_log.invoice_id
        self.assertTrue(invoice)
        self.assertEqual(invoice.invoice_line_ids[0].product_id, product)

    def test_process_xml_creates_vendor_bill(self):
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertTrue(mail_log.invoice_id)
        self.assertEqual(mail_log.invoice_id.move_type, 'in_invoice')
        self.assertEqual(mail_log.invoice_id.ref, 'FV-TEST-001')
        self.assertEqual(mail_log.company_id, self.company)

    def test_duplicate_document_fails(self):
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')

        duplicate_log = self._create_mail_log_with_xml()
        duplicate_log._process_supplier_mail()
        self.assertEqual(duplicate_log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation.fail_reason_duplicate',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(duplicate_log.fail_reason_id, reason)

    def test_expired_document_goes_to_manual_review(self):
        expired_xml = SAMPLE_UBL_XML.replace(
            b'<cbc:IssueDate>2026-05-15</cbc:IssueDate>',
            b'<cbc:IssueDate>2020-01-15</cbc:IssueDate>',
        )
        mail_log = self._create_mail_log_with_xml(expired_xml)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    def test_invalid_receiver_nit_fails(self):
        bad_xml = SAMPLE_UBL_XML.replace(
            b'<cbc:CompanyID>901000111</cbc:CompanyID>',
            b'<cbc:CompanyID>999999999</cbc:CompanyID>',
        )
        mail_log = self._create_mail_log_with_xml(bad_xml)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'failed')

    def test_find_company_by_vat_digits_only(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        company = processor._find_company_by_vat('901.000.111-5')
        self.assertEqual(company, self.company)

    def test_vats_match_ignores_check_digit_after_hyphen(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        self.assertEqual(processor._vat_base('900843898-9'), '900843898')
        self.assertEqual(processor._vat_digits('900843898-9'), '9008438989')
        self.assertTrue(processor._vats_match('900843898', '900843898-9'))
        self.assertTrue(processor._vats_match('900843898-9', '900.843.898-9'))
        self.assertTrue(processor._vats_match('9008438989', '900843898-9'))
        self.assertTrue(processor._vats_match('900.843.898', '900843898-9'))
        self.assertFalse(processor._vats_match('900843898', '800111222-1'))
        self.assertFalse(processor._vats_match('', '900843898-9'))

    def test_find_company_by_name_without_nit(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        company = processor._resolve_customer_company({
            'customer_vat': '',
            'customer_name': self.company.name,
        })
        self.assertEqual(company, self.company)

    def test_find_company_by_exact_name_when_vat_mismatches(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = {
            'customer_vat': 'US-99-9999999',
            'customer_name': self.company.name,
        }
        company = processor._resolve_customer_company(parsed)
        self.assertEqual(company, self.company)
        self.assertEqual(parsed['_company_match']['field'], 'name')

    def test_force_company_overrides_document_receiver(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        other = self.env['res.company'].create({
            'name': 'Destiny US Test Co',
        })
        mail_log = self._create_mail_log_with_xml()
        mail_log.force_company_id = other
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = {
            'customer_vat': self.company.vat,
            'customer_name': self.company.name,
        }
        company = processor._resolve_customer_company(parsed)
        self.assertEqual(company, other)
        self.assertEqual(parsed['_company_match']['field'], 'force_company')

    def test_email_empresa_overrides_document_receiver(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        other = self.env['res.company'].create({
            'name': 'Destiny US',
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura proveedor — Empresa: Destiny US',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        hints = processor._extract_email_company_hints()
        self.assertTrue(any('Destiny US' in hint for hint in hints))
        parsed = {
            'customer_vat': self.company.vat or '901000111',
            'customer_name': 'Destiny CO',
        }
        company = processor._resolve_customer_company(parsed)
        self.assertEqual(company, other)
        self.assertEqual(parsed['_company_match']['field'], 'email_empresa')

    def test_document_company_used_when_no_email_empresa(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura sin etiqueta de empresa',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        self.assertFalse(processor._extract_email_company_hints())
        parsed = {
            'customer_vat': '',
            'customer_name': self.company.name,
        }
        company = processor._resolve_customer_company(parsed)
        self.assertEqual(company, self.company)
        self.assertEqual(parsed['_company_match']['field'], 'name')

    def test_email_empresa_company_match_before_synonym(self):
        """Full company name match wins before synonym labels."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        company_us = self.env['res.company'].create({
            'name': 'Destiny US LLC',
        })
        company_other = self.env['res.company'].create({
            'name': 'Other Holding SA',
        })
        self.env['bo.supplier.automation.company.synonym'].create({
            'name': 'Destiny US',
            'vat': 'US-11-1111111',
            'company_id': company_other.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura — Empresa: Destiny US',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        company = processor._find_company_by_routing_hint('Destiny US')
        self.assertEqual(company, company_us)

    def test_email_empresa_falls_back_to_synonym_when_no_company(self):
        """Synonyms are used only when no company name matches."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        company_us = self.env['res.company'].create({
            'name': 'Destiny Operations US',
        })
        self.env['bo.supplier.automation.company.synonym'].create({
            'name': 'Destiny US',
            'vat': 'US-22-2222222',
            'company_id': company_us.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura — Empresa: Destiny US',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        company = processor._find_company_by_routing_hint('Destiny US')
        self.assertEqual(company, company_us)

    def test_supplier_not_found_does_not_create_partner(self):
        mail_log = self._create_mail_log_with_xml(
            SAMPLE_UBL_XML.replace(b'900123456', b'800999888'),
        )
        partners_before = self.env['res.partner'].search_count([
            ('vat', 'ilike', '800999888'),
        ])
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'failed')
        self.assertEqual(
            mail_log.fail_reason_id,
            self.env.ref('bo_supplier_automation.fail_reason_supplier_not_found'),
        )
        partners_after = self.env['res.partner'].search_count([
            ('vat', 'ilike', '800999888'),
        ])
        self.assertEqual(partners_before, partners_after)

    def test_supplier_match_reports_vat_field(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        partner, match = processor._find_supplier_partner(
            self.company,
            vat='900123456',
            supplier_name='Otro Nombre',
            email='correo-incorrecto@example.com',
        )
        self.assertEqual(partner, self.sample_supplier)
        self.assertEqual(match['field'], 'vat')
        self.assertIn('document number', (match.get('reason') or '').lower())

    def test_supplier_match_by_name_ignores_email(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        other = self.env['res.partner'].create({
            'name': 'Proveedor Solo Por Nombre SAS',
            'email': 'unico-match@example.com',
            'supplier_rank': 1,
            'company_id': self.company.id,
        })
        partner, match = processor._find_supplier_partner(
            self.company,
            vat='',
            supplier_name='Proveedor Solo Por Nombre SAS',
            email='unico-match@example.com',
        )
        self.assertEqual(partner, other)
        self.assertEqual(match['field'], 'name')
        self.assertIn('name', (match.get('reason') or '').lower())
        # Wrong VAT must not fall back to email; name still works alone.
        partner2, match2 = processor._find_supplier_partner(
            self.company,
            vat='111222333',
            supplier_name='Proveedor Solo Por Nombre SAS',
            email='unico-match@example.com',
        )
        self.assertEqual(partner2, other)
        self.assertEqual(match2['field'], 'name')

    def _create_zip_attachment(self, members, name='documentos.zip'):
        import zipfile
        from io import BytesIO

        buffer = BytesIO()
        with zipfile.ZipFile(buffer, 'w') as zf:
            for member_name, content in members:
                zf.writestr(member_name, content)
        return self.env['ir.attachment'].create({
            'name': name,
            'type': 'binary',
            'datas': base64.b64encode(buffer.getvalue()),
            'mimetype': 'application/zip',
        })

    def test_zip_extracts_pdf_for_evaluation(self):
        pdf_bytes = b'%PDF-1.4 fake pdf content for zip test'
        attachment = self._create_zip_attachment([
            ('factura_proveedor.pdf', pdf_bytes),
        ])
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test ZIP Mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        pdfs = processor._get_pdf_attachments(mail_log.attachment_ids)
        self.assertTrue(pdfs)
        self.assertTrue(any(
            '.pdf' in (att.name or '').lower() for att in pdfs
        ))

    def test_zip_with_pdf_and_xml_prefers_pdf(self):
        attachment = self._create_zip_attachment([
            ('ad090084389800026432477.pdf', b'%PDF-1.4 graphic invoice'),
            ('ad090084389800026432477.xml', SAMPLE_UBL_XML),
        ])
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test ZIP PDF+XML',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        zip_pdfs = processor._extract_pdfs_from_zip_attachments(
            mail_log.attachment_ids, post_chatter=False,
        )
        intake = processor._resolve_document_intake(
            mail_log.attachment_ids, zip_pdfs=zip_pdfs,
        )
        self.assertEqual(intake['kind'], 'pdf')
        self.assertEqual(intake['origin'], 'zip_pdf')
        self.assertTrue(intake['pdf'])
        self.assertFalse(intake['xml_content'])

    def test_zip_without_pdf_uses_xml(self):
        attachment = self._create_zip_attachment([
            ('factura.xml', SAMPLE_UBL_XML),
        ])
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Test ZIP XML only',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        zip_pdfs = processor._extract_pdfs_from_zip_attachments(
            mail_log.attachment_ids, post_chatter=False,
        )
        intake = processor._resolve_document_intake(
            mail_log.attachment_ids, zip_pdfs=zip_pdfs,
        )
        self.assertEqual(intake['kind'], 'xml')
        self.assertEqual(intake['origin'], 'zip_xml')
        parsed = processor.parse_xml_invoice(intake['xml_content'])
        self.assertEqual(parsed['invoice_ref'], 'FV-TEST-001')

    def test_email_without_po_fails_when_required(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.require_purchase_order',
            'True',
        )
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation.fail_reason_po_required',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(mail_log.fail_reason_id, reason)
        self.assertFalse(mail_log.invoice_id)
        self.assertFalse(mail_log.purchase_order_id)

    def test_email_matches_po_from_xml_order_reference(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.require_purchase_order',
            'True',
        )
        partner = self.sample_supplier
        product = self.env['product.product'].create({
            'name': 'Hosting Odoo',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 75000.0,
        })
        order = self.env['purchase.order'].create({
            'partner_id': partner.id,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'name': product.display_name,
                'product_qty': 2.0,
                'product_uom': product.uom_id.id,
                'price_unit': 75000.0,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        xml_with_po = SAMPLE_UBL_XML.replace(
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>',
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>\n    <cac:OrderReference>'
            b'<cbc:ID>%s</cbc:ID></cac:OrderReference>' % order.name.encode(),
        )
        mail_log = self._create_mail_log_with_xml(xml_with_po)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.purchase_order_id, order)
        self.assertTrue(mail_log.invoice_id)
        self.assertEqual(mail_log.invoice_id.invoice_origin, order.name)

    def test_xml_without_cufe_is_support_document(self):
        xml = SAMPLE_UBL_XML.replace(
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>',
            b'',
        ).replace(
            b'<cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode>',
            b'<cbc:InvoiceTypeCode>05</cbc:InvoiceTypeCode>',
        )
        mail_log = self._create_mail_log_with_xml(xml)
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(xml)
        self.assertEqual(parsed['document_kind'], 'support_document')
        self.assertFalse(processor._should_send_dian_ack(parsed))

    def test_support_document_goes_to_manual_review(self):
        """Cuentas de cobro / documento soporte always land in manual_review."""
        xml = SAMPLE_UBL_XML.replace(
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>',
            b'',
        ).replace(
            b'<cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode>',
            b'<cbc:InvoiceTypeCode>05</cbc:InvoiceTypeCode>',
        ).replace(
            b'<cbc:ID>FV-TEST-001</cbc:ID>',
            b'<cbc:ID>CC-TEST-001</cbc:ID>',
        )
        mail_log = self._create_mail_log_with_xml(xml)
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.document_kind, 'support_document')
        self.assertTrue(mail_log.invoice_id)
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    def test_electronic_invoice_goes_to_manual_review(self):
        """Every bill created from the automation log starts in manual_review."""
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertTrue(mail_log.invoice_id)
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    def test_resolve_currency_rejects_unknown_code(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        currency, error = processor._resolve_currency(
            self.company, {'currency_code': 'ZZZ'},
        )
        self.assertFalse(currency)
        self.assertIn('ZZZ', error)

    def test_resolve_currency_uses_active_iso_code(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        currency, error = processor._resolve_currency(
            self.company, {'currency_code': self.company.currency_id.name},
        )
        self.assertFalse(error)
        self.assertEqual(currency, self.company.currency_id)

    def test_process_without_attachments_skips_gemini(self):
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Mail without documents',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        with patch(
            'odoo.addons.bo_supplier_automation.models'
            '.bo_supplier_automation_processor.BoSupplierAutomationProcessor'
            '._gemini_generate',
        ) as mock_gemini:
            mail_log._process_supplier_mail()
            mock_gemini.assert_not_called()
        self.assertEqual(mail_log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation.fail_reason_no_attachments',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(mail_log.fail_reason_id, reason)

    def test_vendor_bill_copies_fiscal_analysis(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(SAMPLE_UBL_XML)
        parsed['fiscal_analysis'] = 'IVA 19% nacional. Base supera UVT.'
        parsed['currency_id'] = self.company.currency_id.id
        move = processor._create_vendor_bill(self.company, parsed)
        self.assertEqual(move.fiscal_analysis, 'IVA 19% nacional. Base supera UVT.')
        self.assertTrue(move.currency_id)

    def test_exterior_vendor_bill_sets_is_out_country(self):
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(SAMPLE_UBL_XML)
        parsed['operation_origin'] = 'exterior'
        parsed['supplier_country'] = 'US'
        parsed['currency_id'] = self.company.currency_id.id
        self.assertTrue(processor._is_exterior_document(parsed))
        self.assertFalse(processor._should_send_dian_ack(parsed))
        move = processor._create_vendor_bill(self.company, parsed)
        if 'is_out_country' in move._fields:
            self.assertTrue(move.is_out_country)

    def test_dian_ack_creates_only_event_030(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels import (
            BoSupplierAutomationJorelsService,
        )
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = processor.parse_xml_invoice(SAMPLE_UBL_XML)
        parsed['currency_id'] = self.company.currency_id.id
        move = processor._create_vendor_bill(self.company, parsed)
        other_company = self.env['res.company'].create({
            'name': 'Other Co DIAN Ack Test',
        })
        # Even if the env company is wrong (cron/user), radian must use the move company.
        service = BoSupplierAutomationJorelsService(
            self.env.with_company(other_company),
        )
        radian = service._get_or_create_ack_radian(move)
        self.assertTrue(radian)
        self.assertEqual(radian.company_id, move.company_id)
        self.assertEqual(radian.type, 'supplier')
        if radian.event_id:
            self.assertEqual(radian.event_id.code, '030')
        radians = self.env['l10n_co_edi_jorels.radian'].search([
            ('move_id', '=', move.id),
        ])
        self.assertEqual(len(radians), 1)
        # Realign draft radians that were saved under the wrong company.
        if radians.state == 'draft':
            radians.sudo().write({'company_id': other_company.id})
        fixed = service._get_or_create_ack_radian(move)
        self.assertEqual(fixed.company_id, move.company_id)
        radians = self.env['l10n_co_edi_jorels.radian'].search([
            ('move_id', '=', move.id),
        ])
        self.assertEqual(len(radians), 1)
        self.assertEqual(radians.mapped('event_id.code'), ['030'])
        self.assertEqual(radians.company_id, move.company_id)

    def _create_image_attachment(self, name='factura.png', size=20000, mimetype='image/png'):
        payload = b'\x89PNG\r\n\x1a\n' + (b'X' * max(size, 16))
        return self.env['ir.attachment'].create({
            'name': name,
            'type': 'binary',
            'datas': base64.b64encode(payload),
            'mimetype': mimetype,
        })

    def test_image_is_valid_attachment(self):
        attachment = self._create_image_attachment()
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Image mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        self.assertTrue(processor._is_valid_attachment(attachment))
        self.assertTrue(processor._is_image_attachment(attachment))
        self.assertTrue(processor._is_gemini_image_attachment(attachment))
        intake = processor._resolve_document_intake(mail_log.attachment_ids)
        self.assertEqual(intake['kind'], 'image')
        self.assertEqual(intake['origin'], 'loose_image')
        self.assertEqual(
            processor._gemini_media_mime_type(attachment),
            'image/png',
        )

    def test_xml_is_preferred_over_image(self):
        image = self._create_image_attachment()
        xml_att = self.env['ir.attachment'].create({
            'name': 'invoice.xml',
            'type': 'binary',
            'datas': base64.b64encode(SAMPLE_UBL_XML),
            'mimetype': 'application/xml',
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'XML + image',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, (xml_att | image).ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        intake = processor._resolve_document_intake(mail_log.attachment_ids)
        self.assertEqual(intake['kind'], 'xml')

    def test_signature_image_is_not_sent_to_gemini(self):
        logo = self._create_image_attachment(name='image001.png', size=4000)
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Signature only',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, logo.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        self.assertTrue(processor._is_valid_attachment(logo))
        self.assertFalse(processor._is_gemini_image_attachment(logo))
        intake = processor._resolve_document_intake(mail_log.attachment_ids)
        self.assertFalse(intake['kind'])

    def test_zip_extracts_image_for_evaluation(self):
        image_bytes = b'\x89PNG\r\n\x1a\n' + (b'X' * 20000)
        attachment = self._create_zip_attachment([
            ('cuenta_cobro.png', image_bytes),
        ])
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'ZIP image',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        extracted = processor._extract_pdfs_from_zip_attachments(
            mail_log.attachment_ids, post_chatter=False,
        )
        self.assertTrue(extracted)
        self.assertTrue(processor._is_image_attachment(extracted[0]))
        intake = processor._resolve_document_intake(
            mail_log.attachment_ids, zip_visuals=extracted,
        )
        self.assertEqual(intake['kind'], 'image')
        self.assertEqual(intake['origin'], 'zip_image')

    def test_resolve_journal_uses_company_journals(self):
        if not self.journal:
            self.skipTest('Need a purchase journal on the main company')
        company_b = self.env['res.company'].create({
            'name': 'Supplier Automation Co B',
        })
        journal_b = self.env['account.journal'].create({
            'name': 'Compras B',
            'code': 'CMPB',
            'type': 'purchase',
            'company_id': company_b.id,
        })
        invoice_journal = self.env['account.journal'].create({
            'name': 'Facturas A',
            'code': 'FCTA',
            'type': 'purchase',
            'company_id': self.company.id,
        })
        self.company.write({
            'supplier_automation_invoice_journal_id': invoice_journal.id,
            'supplier_automation_support_journal_id': self.journal.id,
        })
        company_b.write({
            'supplier_automation_invoice_journal_id': journal_b.id,
            'supplier_automation_support_journal_id': journal_b.id,
        })
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        invoice_payload = {
            'document_kind': 'invoice',
            'cufe': 'cufe-company-journal',
            'has_cufe': True,
        }
        journal_a, kind = processor._resolve_journal(self.company, dict(invoice_payload))
        self.assertEqual(kind, 'invoice')
        self.assertEqual(journal_a, invoice_journal)
        journal_support, kind_support = processor._resolve_journal(
            self.company, {'document_kind': 'support_document'},
        )
        self.assertEqual(kind_support, 'support_document')
        self.assertEqual(journal_support, self.journal)
        journal_other, _kind = processor._resolve_journal(company_b, dict(invoice_payload))
        self.assertEqual(journal_other, journal_b)
        self.assertEqual(journal_other.company_id, company_b)

    def test_support_document_bill_gets_journal_resolution(self):
        """Documento soporte journal resolution must be set on create (Jorels race)."""
        if not self.journal:
            self.skipTest('Need a purchase journal on the main company')
        if 'resolution_invoice_id' not in self.journal._fields:
            self.skipTest('Jorels resolution fields not installed')
        TypeDoc = self.env['l10n_co_edi_jorels.type_documents'].sudo()
        type_ds = TypeDoc.search([('code', '=', '05')], limit=1)
        if not type_ds:
            type_ds = TypeDoc.browse(12)
        if not type_ds.exists():
            self.skipTest('DIAN type document 05 / id 12 not available')
        resolution = self.env['l10n_co_edi_jorels.resolution'].sudo().create({
            'resolution_api_sync': False,
            'resolution_type_document_id': type_ds.id,
            'resolution_prefix': 'DS',
            'resolution_resolution': '18760000001',
            'resolution_resolution_date': '2026-01-01',
            'resolution_technical_key': 'test-ds-key',
            'resolution_from': '1',
            'resolution_to': '5000',
            'resolution_date_from': '2026-01-01',
            'resolution_date_to': '2027-01-01',
            'company_id': self.company.id,
        })
        support_journal = self.env['account.journal'].create({
            'name': 'Documento Soporte Test',
            'code': 'DSTT',
            'type': 'purchase',
            'company_id': self.company.id,
            'resolution_invoice_id': resolution.id,
        })
        self.company.write({
            'supplier_automation_support_journal_id': support_journal.id,
        })
        partner = self.env['res.partner'].create({
            'name': 'Proveedor DS Resolution',
            'vat': '900777666',
            'supplier_rank': 1,
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'DS resolution mail',
            'sender': 'ds@test.com',
            'state': 'queued',
        })
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        move = processor._create_vendor_bill(
            self.company,
            {
                'document_kind': 'support_document',
                'document_kind_label': 'documento_soporte',
                'invoice_ref': 'DS-RES-1',
                'invoice_date': '2026-03-01',
                'supplier_vat': partner.vat,
                'supplier_name': partner.name,
                '_resolved_partner': partner,
                'lines': [{
                    'name': 'Servicio DS',
                    'quantity': 1.0,
                    'price_unit': 100000.0,
                }],
            },
            manual_review=True,
        )
        self.assertEqual(move.journal_id, support_journal)
        self.assertTrue(
            move.resolution_id,
            'Support journal resolution must be applied on bill create',
        )
        self.assertEqual(move.resolution_id, resolution)
        if 'ei_type_document' in move._fields:
            self.assertEqual(move.ei_type_document, 'doc_support')

    def test_resolve_journal_ignores_other_company_global_param(self):
        if not self.journal:
            self.skipTest('Need a purchase journal on the main company')
        company_b = self.env['res.company'].create({
            'name': 'Supplier Automation Co C',
        })
        journal_b = self.env['account.journal'].create({
            'name': 'Compras C',
            'code': 'CMPC',
            'type': 'purchase',
            'company_id': company_b.id,
        })
        self.company.supplier_automation_invoice_journal_id = False
        self.company.supplier_automation_support_journal_id = False
        company_b.supplier_automation_invoice_journal_id = False
        company_b.supplier_automation_support_journal_id = False
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.invoice_journal_id',
            str(self.journal.id),
        )
        mail_log = self._create_mail_log_with_xml()
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        journal, _kind = processor._resolve_journal(company_b, {
            'document_kind': 'invoice',
            'cufe': 'cufe-other-company',
            'has_cufe': True,
        })
        self.assertTrue(journal)
        self.assertEqual(journal.company_id, company_b)
        self.assertNotEqual(journal, self.journal)
        self.assertEqual(journal, journal_b)

    def test_prefers_invoice_named_pdf_among_many(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Multi PDF mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        other = self.env['ir.attachment'].create({
            'name': 'catalogo_servicios.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 other'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        invoice_pdf = self.env['ir.attachment'].create({
            'name': 'Factura_Hosting_Agosto.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 invoice'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        receipt = self.env['ir.attachment'].create({
            'name': 'recibo_pago.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 receipt'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        mail_log.write({
            'attachment_ids': [(6, 0, [other.id, invoice_pdf.id, receipt.id])],
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        preferred = processor._select_preferred_document_attachment(
            other | invoice_pdf | receipt,
        )
        self.assertEqual(preferred, invoice_pdf)

        account_bill = self.env['ir.attachment'].create({
            'name': 'Cuenta de Cobro Junio 2026.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 cuenta'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        preferred = processor._select_preferred_document_attachment(
            other | invoice_pdf | account_bill,
        )
        self.assertEqual(preferred, account_bill)

        english = self.env['ir.attachment'].create({
            'name': 'Vendor_Invoice_August.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 en'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        preferred = processor._select_preferred_document_attachment(
            other | english,
        )
        self.assertEqual(preferred, english)

        # Custom keyword from Configuration wins over defaults.
        self.env['bo.supplier.automation.document.name.priority'].create({
            'name': 'orden de compra',
            'priority': 200,
            'match_mode': 'contains',
        })
        po_pdf = self.env['ir.attachment'].create({
            'name': 'Orden_de_Compra_Proveedor.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 po'),
            'mimetype': 'application/pdf',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        preferred = processor._select_preferred_document_attachment(
            other | invoice_pdf | po_pdf,
        )
        self.assertEqual(preferred, po_pdf)

        attached = processor._pick_source_documents_for_move(
            other | invoice_pdf | po_pdf,
            preferred_document=preferred,
        )
        # All valid email attachments go to the invoice; preferred only
        # influences Gemini evaluation order, not which files are linked.
        self.assertIn(po_pdf, attached)
        self.assertIn(other, attached)
        self.assertIn(invoice_pdf, attached)

    def test_cc_prefix_classifies_as_cuenta_cobro(self):
        """Document numbers starting with CC are treated as cuenta de cobro."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'CC-2026-001 honorarios',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        self.assertTrue(processor._looks_like_cuenta_cobro_ref('CC-2026-001'))
        self.assertTrue(processor._looks_like_cuenta_cobro_ref('CC123'))
        self.assertFalse(processor._looks_like_cuenta_cobro_ref('CC'))
        self.assertFalse(processor._looks_like_cuenta_cobro_ref('FV-001'))
        parsed = {
            'invoice_ref': 'CC-2026-001',
            'has_cufe': False,
            'document_kind': 'invoice',
        }
        kind = processor._classify_document_kind(parsed)
        self.assertEqual(kind, 'support_document')
        self.assertEqual(parsed['document_kind_label'], 'cuenta_cobro')
        self.assertGreater(
            processor._score_document_filename('CC-2026-001.pdf'),
            0,
        )

    def test_filename_priority_beats_file_type_over_social_security(self):
        """Cuenta de cobro in DOCX must win over social-security PDF."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Portal cuenta + seguridad',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'source': 'portal',
        })
        cuenta = self.env['ir.attachment'].create({
            'name': 'Cuenta_de_cobro_Marzo.docx',
            'type': 'binary',
            'datas': base64.b64encode(b'PK\x03\x04fake-docx'),
            'mimetype': (
                'application/vnd.openxmlformats-officedocument.'
                'wordprocessingml.document'
            ),
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        social = self.env['ir.attachment'].create({
            'name': 'Social security - planilla.pdf',
            'type': 'binary',
            'datas': base64.b64encode(b'%PDF-1.4 social security big file' + b'x' * 5000),
            'mimetype': 'application/pdf',
            'description': 'Social security support',
            'res_model': 'bo.supplier.automation.mail.log',
            'res_id': mail_log.id,
        })
        mail_log.write({
            'attachment_ids': [(6, 0, [cuenta.id, social.id])],
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        intake = processor._resolve_document_intake(mail_log.attachment_ids)
        self.assertEqual(intake['kind'], 'text')
        self.assertEqual(intake['pdf'], cuenta)
        self.assertEqual(intake['origin'], 'loose_text')

        attached = processor._pick_source_documents_for_move(
            mail_log.attachment_ids,
            preferred_document=intake['pdf'],
        )
        self.assertIn(cuenta, attached)
        self.assertIn(social, attached)

    def test_match_supplier_product_partial_name_with_period(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        partner = self.env['res.partner'].create({
            'name': 'Proveedor Servicios Parcial',
            'vat': '900555111',
            'supplier_rank': 1,
        })
        hosting = self.env['product.product'].create({
            'name': 'Hosting Cloud',
            'type': 'service',
            'purchase_ok': True,
        })
        maintenance = self.env['product.product'].create({
            'name': 'Mantenimiento Interno',
            'type': 'service',
            'purchase_ok': True,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': hosting.product_tmpl_id.id,
            'product_id': hosting.id,
            'product_name': 'Hosting',
            'price': 100.0,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': maintenance.product_tmpl_id.id,
            'product_id': maintenance.id,
            'product_name': 'Mantenimiento y servicios',
            'price': 200.0,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Partial product match',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        matched_hosting = processor._match_supplier_product(
            partner, self.company, name='Hosting agosto 2026',
        )
        self.assertEqual(matched_hosting, hosting)
        matched_maint = processor._match_supplier_product(
            partner,
            self.company,
            name='Mantenimiento y servicios Junio 2026',
        )
        self.assertEqual(matched_maint, maintenance)

        development = self.env['product.product'].create({
            'name': 'Desarrollo Toyota interno',
            'type': 'service',
            'purchase_ok': True,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': development.product_tmpl_id.id,
            'product_id': development.id,
            'product_name': 'Cobro de servicios de desarrollo',
            'price': 300.0,
        })
        matched_dev = processor._match_supplier_product(
            partner,
            self.company,
            name='Cobro de servicios de desarrollo para procesos de Toyota',
        )
        self.assertEqual(matched_dev, development)

        # Longest ILIKE match wins over a shorter overlapping name.
        short = self.env['product.product'].create({
            'name': 'Cobro corto',
            'type': 'service',
            'purchase_ok': True,
        })
        self.env['product.supplierinfo'].create({
            'partner_id': partner.id,
            'product_tmpl_id': short.product_tmpl_id.id,
            'product_id': short.id,
            'product_name': 'Cobro de servicios',
            'price': 50.0,
        })
        matched_longest = processor._match_supplier_product(
            partner,
            self.company,
            name='Cobro de servicios de desarrollo para procesos de Toyota',
        )
        self.assertEqual(matched_longest, development)

    def test_match_analytic_account_exact_case_insensitive(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        Analytic = self.env['account.analytic.account']
        marketing = Analytic.create({
            'name': 'Marketing Digital',
            'code': 'MKT-01',
            'company_id': self.company.id,
        })
        Analytic.create({
            'name': 'Marketing Digital HQ',
            'code': 'MKT-HQ',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura con Centro de costos: marketing digital',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        hints = processor._extract_cost_center_hint({
            'cost_center': 'MARKETING DIGITAL',
        })
        matched, note = processor._match_analytic_account(self.company, hints)
        self.assertEqual(matched, marketing)
        self.assertIn('matched exactly', note)

    def test_match_analytic_exact_name_beats_wrong_catalog_id(self):
        """Full name in email wins even if Gemini suggests another catalog id."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        Analytic = self.env['account.analytic.account']
        marketing = Analytic.create({
            'name': 'Marketing Digital HQ',
            'code': 'MKT-99',
            'company_id': self.company.id,
        })
        nomina = Analytic.create({
            'name': 'Nómina Operaciones HQ',
            'code': 'NOM-99',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura Centro de costos: Marketing Digital HQ',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        matched, note = processor._match_analytic_account(
            self.company,
            hints=['Marketing Digital HQ'],
            analytic_id=nomina.id,
        )
        self.assertEqual(matched, marketing)
        self.assertIn('matched exactly', note)

    def test_match_analytic_account_by_catalog_id(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        Analytic = self.env['account.analytic.account']
        marketing = Analytic.create({
            'name': 'Marketing Digital HQ',
            'code': 'MKT-99B',
            'company_id': self.company.id,
        })
        Analytic.create({
            'name': 'Nómina Operaciones HQ',
            'code': 'NOM-99B',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura genérica sin centro',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        matched, note = processor._match_analytic_account(
            self.company,
            hints=['texto ambiguo que no debería ganar'],
            analytic_id=marketing.id,
        )
        self.assertEqual(matched, marketing)
        self.assertIn(str(marketing.id), note)

    def test_match_analytic_account_rejects_weak_hint(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        Analytic = self.env['account.analytic.account']
        Analytic.create({
            'name': 'Marketing Digital',
            'code': 'MKT-02',
            'company_id': self.company.id,
        })
        Analytic.create({
            'name': 'Nómina Operaciones',
            'code': 'NOM-02',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura sin centro claro',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        matched, note = processor._match_analytic_account(
            self.company,
            hints=['costo'],
        )
        self.assertFalse(matched)
        self.assertFalse(note)

    def test_match_analytic_fuzzy_only_when_no_exact(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        Analytic = self.env['account.analytic.account']
        marketing = Analytic.create({
            'name': 'Marketing Digital Corporativo',
            'code': 'MKT-FUZZ',
            'company_id': self.company.id,
        })
        Analytic.create({
            'name': 'Nómina Operaciones Corporativo',
            'code': 'NOM-FUZZ',
            'company_id': self.company.id,
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Factura Centro de costos: Marketing Digital Corporativo Extra',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        # Near-full phrase without exact equality → fuzzy path.
        matched, note = processor._match_analytic_account(
            self.company,
            hints=['Marketing Digital Corporativo Extra'],
        )
        self.assertEqual(matched, marketing)
        self.assertIn('similarity', note)

    def test_colombian_expense_catalog_filters_eight_digit_codes(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        colombia = self.env.ref('base.co')
        self.company.country_id = colombia
        Account = self.env['account.account'].sudo()
        existing = Account.search([
            ('account_type', 'in', ['expense', 'expense_direct_cost']),
            '|',
            ('company_id', '=', self.company.id),
            ('company_ids', 'in', [self.company.id]),
        ], limit=1)
        if not existing:
            self.skipTest('No expense account available to clone codes')
        # Ensure at least one 8-digit and one shorter code exist when possible.
        eight = Account.search([
            ('code', '=like', '________'),
            ('account_type', 'in', ['expense', 'expense_direct_cost']),
        ], limit=1)
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'PUC 8 digitos',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'company_id': self.company.id,
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        accounts, catalog = processor._get_expense_account_catalog(self.company)
        self.assertTrue(processor._is_colombian_company(self.company))
        for account in accounts:
            self.assertEqual(
                len(re.sub(r'[^0-9]', '', account.code or '')),
                8,
                account.code,
            )
        for item in catalog:
            self.assertEqual(
                len(re.sub(r'[^0-9]', '', item.get('code') or '')),
                8,
            )
        if eight:
            matched, _note = processor._match_expense_account(
                self.company, code=eight.code,
            )
            self.assertEqual(matched, eight)

    def test_support_document_copies_po_analytic_distribution_on_line(self):
        """Cuenta de cobro via AI/portal: PO analytic_distribution lands on bill lines.

        Simulates a generic AI line (different product/description) linked to a
        confirmed PO that already has analytic distribution.
        """
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        if 'analytic_distribution' not in self.env['purchase.order.line']._fields:
            self.skipTest('analytic_distribution not available')

        Analytic = self.env['account.analytic.account']
        analytic_vals = {
            'name': 'CECO Portal Cuenta Cobro',
            'code': 'CC-PORTAL-01',
            'company_id': self.company.id,
        }
        if 'plan_id' in Analytic._fields:
            plan = self.env['account.analytic.plan'].search([], limit=1)
            if not plan:
                plan = self.env['account.analytic.plan'].create({'name': 'Projects'})
            analytic_vals['plan_id'] = plan.id
        analytic = Analytic.create(analytic_vals)
        distribution = {str(analytic.id): 100.0}

        partner = self.sample_supplier
        po_product = self.env['product.product'].create({
            'name': 'Servicio consultoría Destiny',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 150000.0,
        })
        # Different product than the AI bill line so matching cannot rely on product_id.
        bill_product = self.env['product.product'].create({
            'name': 'Gasto genérico AI',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 150000.0,
        })
        order = self.env['purchase.order'].create({
            'partner_id': partner.id,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': po_product.id,
                'name': 'Consultoría mes de mayo',
                'product_qty': 1.0,
                'product_uom': po_product.uom_id.id,
                'price_unit': 150000.0,
                'date_planned': fields.Datetime.now(),
                'analytic_distribution': distribution,
            })],
        })
        order.button_confirm()
        self.assertEqual(
            order.order_line[:1].analytic_distribution,
            distribution,
        )

        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Portal cuenta de cobro',
            'sender': partner.email,
            'state': 'queued',
            'source': 'portal',
            'purchase_order_id': order.id,
            'company_id': self.company.id,
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        parsed = {
            'document_kind': 'support_document',
            'document_kind_label': 'cuenta_cobro',
            'supplier_vat': partner.vat,
            'supplier_name': partner.name,
            'invoice_ref': 'CC-AI-001',
            'invoice_date': fields.Date.today(),
            'amount_total': 150000.0,
            'currency_id': self.company.currency_id.id,
            'lines': [{
                'name': 'Cuenta de cobro honorarios mayo',
                'quantity': 1.0,
                'price_unit': 150000.0,
            }],
            '_resolved_partner': partner,
        }
        # Force default product path (no vendor match) like a weak AI extraction.
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.default_product_id',
            str(bill_product.id),
        )
        move = processor._create_vendor_bill(
            self.company, parsed, manual_review=True,
        )
        processor._link_bill_to_purchase_order(move)

        bill_lines = move.invoice_line_ids.filtered(lambda line: not line.display_type)
        self.assertTrue(bill_lines)
        self.assertEqual(bill_lines[:1].purchase_line_id, order.order_line[:1])
        self.assertEqual(bill_lines[:1].analytic_distribution, distribution)

    def test_rejection_translate_does_not_use_env_with_context(self):
        """Odoo 17 Environment has no with_context; translation must not crash."""
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
            BoSupplierAutomationProcessor,
        )
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Portal rejection translate',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'source': 'portal',
        })
        processor = BoSupplierAutomationProcessor(self.env, mail_log)
        source = 'Purchase order %s is not confirmed.'
        translated = processor._rejection_translate('es_CO', source)
        self.assertTrue(translated)
        # With params formatting path used by portal fails.
        detail = processor._translate_fail_description(
            source, 'OCD00019',
        )
        self.assertIn('OCD00019', detail)
