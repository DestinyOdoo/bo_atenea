# -*- coding: utf-8 -*-

import base64
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from .test_processor import SAMPLE_UBL_XML


@tagged('post_install', '-at_install', 'bo_supplier_automation')
class TestBoSupplierAutomationJorels(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({'vat': '901000111'})
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.async_enabled',
            'False',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack',
            'True',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack_validate',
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
        cls.env['res.partner'].create({
            'name': 'Proveedor Hosting',
            'vat': '900123456',
            'supplier_rank': 1,
            'email': 'proveedor@test.com',
        })
        attachment = self.env['ir.attachment'].create({
            'name': 'invoice.xml',
            'type': 'binary',
            'datas': base64.b64encode(SAMPLE_UBL_XML),
            'mimetype': 'application/xml',
        })
        return self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Jorels Test Mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })

    @patch(
        'odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels'
        '.BoSupplierAutomationJorelsService.process_acknowledgment',
    )
    def test_dian_ack_success_marks_mail_log(self, mock_ack):
        mock_ack.return_value = 'success'
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.dian_ack_state, 'success')

    @patch(
        'odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels'
        '.BoSupplierAutomationJorelsService.process_acknowledgment',
    )
    def test_dian_ack_failure_sets_manual_review(self, mock_ack):
        mock_ack.return_value = 'failed'
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.dian_ack_state, 'failed')
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    @patch(
        'odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels'
        '.BoSupplierAutomationJorelsService.process_acknowledgment',
    )
    def test_dian_ack_pending_when_validate_disabled(self, mock_ack):
        mock_ack.return_value = 'pending'
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.dian_ack_state, 'pending')
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

    def test_dian_ack_validate_flag(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels import (
            BoSupplierAutomationJorelsService,
        )
        service = BoSupplierAutomationJorelsService(self.env)
        self.assertTrue(service.is_enabled())
        self.assertFalse(service.is_auto_validate_enabled())
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack_validate',
            'True',
        )
        self.assertTrue(service.is_auto_validate_enabled())

    def test_dian_ack_disabled_by_config(self):
        from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels import (
            BoSupplierAutomationJorelsService,
        )
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack',
            'False',
        )
        service = BoSupplierAutomationJorelsService(self.env)
        self.assertFalse(service.is_enabled())
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.dian_ack_state, 'not_applicable')

    @patch(
        'odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels'
        '.BoSupplierAutomationJorelsService.process_acknowledgment',
    )
    def test_dian_ack_skipped_for_support_document(self, mock_ack):
        xml = SAMPLE_UBL_XML.replace(
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>',
            b'',
        ).replace(
            b'<cbc:ID>FV-TEST-001</cbc:ID>',
            b'<cbc:ID>DS-NO-CUFE-001</cbc:ID>',
        ).replace(
            b'<cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode>',
            b'<cbc:InvoiceTypeCode>05</cbc:InvoiceTypeCode>',
        )
        attachment = self.env['ir.attachment'].create({
            'name': 'support.xml',
            'type': 'binary',
            'datas': base64.b64encode(xml),
            'mimetype': 'application/xml',
        })
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Jorels DS Mail',
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })
        mail_log._process_supplier_mail()
        mock_ack.assert_not_called()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.document_kind, 'support_document')
        self.assertEqual(mail_log.dian_ack_state, 'skipped')
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')
