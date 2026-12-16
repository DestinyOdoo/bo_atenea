# -*- coding: utf-8 -*-

import base64

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

SAMPLE_UBL_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>FV-TEST-001</cbc:ID>
    <cbc:IssueDate>2026-05-15</cbc:IssueDate>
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
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', cls.company.id),
        ], limit=1)
        if cls.journal:
            cls.env['ir.config_parameter'].sudo().set_param(
                'bo_supplier_automation.default_journal_id',
                str(cls.journal.id),
            )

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
        self.assertEqual(len(parsed['lines']), 1)
        self.assertEqual(parsed['lines'][0]['name'], 'Servicio de hosting cloud')
        self.assertEqual(parsed['lines'][0]['code'], 'HOST-01')
        self.assertEqual(parsed['lines'][0]['quantity'], 2.0)
        self.assertEqual(parsed['lines'][0]['price_unit'], 75000.0)

    def test_vendor_bill_matches_supplierinfo_product(self):
        partner = self.env['res.partner'].create({
            'name': 'Proveedor Hosting',
            'vat': '900123456',
            'supplier_rank': 1,
        })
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
