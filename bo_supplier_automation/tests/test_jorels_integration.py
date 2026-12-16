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
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', cls.company.id),
        ], limit=1)
        if cls.journal:
            cls.env['ir.config_parameter'].sudo().set_param(
                'bo_supplier_automation.default_journal_id',
                str(cls.journal.id),
            )

    def _create_mail_log_with_xml(self):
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
        mock_ack.return_value = True
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.dian_ack_state, 'success')

    @patch(
        'odoo.addons.bo_supplier_automation.models.bo_supplier_automation_jorels'
        '.BoSupplierAutomationJorelsService.process_acknowledgment',
    )
    def test_dian_ack_failure_sets_manual_review(self, mock_ack):
        mock_ack.return_value = False
        mail_log = self._create_mail_log_with_xml()
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        self.assertEqual(mail_log.dian_ack_state, 'failed')
        self.assertEqual(mail_log.invoice_id.state, 'manual_review')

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
