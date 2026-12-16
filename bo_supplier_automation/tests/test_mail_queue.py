# -*- coding: utf-8 -*-

import base64

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.bo_supplier_automation.models.bo_supplier_automation_processor import (
    BoSupplierAutomationProcessor,
)

from .test_processor import SAMPLE_UBL_XML


@tagged('post_install', '-at_install', 'bo_supplier_automation')
class TestBoSupplierAutomationMailQueue(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({'vat': '901000111'})
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.async_enabled',
            'True',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.queue_batch_size',
            '3',
        )
        cls.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.auto_dian_ack',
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

    def _create_queued_log(self, name, invoice_ref='FV-TEST-001'):
        xml_content = SAMPLE_UBL_XML.replace(
            b'<cbc:ID>FV-TEST-001</cbc:ID>',
            ('<cbc:ID>%s</cbc:ID>' % invoice_ref).encode(),
        ).replace(
            b'<cbc:UUID>abc123-cufe-test-uuid</cbc:UUID>',
            ('<cbc:UUID>cufe-%s</cbc:UUID>' % invoice_ref).encode(),
        )
        attachment = self.env['ir.attachment'].create({
            'name': 'invoice.xml',
            'type': 'binary',
            'datas': base64.b64encode(xml_content),
            'mimetype': 'application/xml',
        })
        return self.env['bo.supplier.automation.mail.log'].create({
            'name': name,
            'sender': 'proveedor@test.com',
            'state': 'queued',
            'attachment_ids': [(6, 0, attachment.ids)],
        })

    def test_cron_processes_queued_mails_in_batch(self):
        logs = [
            self._create_queued_log('Mail %s' % index, 'FV-BATCH-%s' % index)
            for index in range(1, 4)
        ]
        self.assertEqual(
            self.env['bo.supplier.automation.mail.log'].search_count([
                ('state', '=', 'queued'),
            ]),
            3,
        )
        self.env['bo.supplier.automation.mail.log']._cron_process_mail_queue()
        for log in logs:
            log.invalidate_recordset()
        self.assertTrue(all(log.state == 'processed' for log in logs))

    def test_reprocess_resets_to_queued(self):
        mail_log = self._create_queued_log('Reprocess Test')
        mail_log._process_supplier_mail()
        self.assertEqual(mail_log.state, 'processed')
        mail_log.action_reprocess()
        self.assertEqual(mail_log.state, 'queued')

    def test_processing_sets_timestamps(self):
        mail_log = self._create_queued_log('Timestamp Test')
        mail_log._process_supplier_mail()
        self.assertTrue(mail_log.processing_started)
        self.assertTrue(mail_log.processing_finished)

    def test_sync_attachments_from_chatter_message(self):
        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Cuenta de Cobro Diciembre',
            'sender': 'proveedor@test.com',
            'state': 'queued',
        })
        attachment = self.env['ir.attachment'].create({
            'name': 'Cuenta de Cobro Diciembre.pdf',
            'type': 'binary',
            'datas': base64.b64encode(SAMPLE_UBL_XML),
            'mimetype': 'application/pdf',
        })
        message = mail_log.message_post(
            body='Factura adjunta',
            attachment_ids=[attachment.id],
        )
        self.assertFalse(mail_log.attachment_ids)
        mail_log._sync_attachments_from_mail()
        self.assertIn(attachment, mail_log.attachment_ids)
        valid = BoSupplierAutomationProcessor(
            mail_log.env, mail_log,
        )._get_valid_attachments()
        self.assertEqual(len(valid), 1)
        self.assertEqual(valid.name, 'Cuenta de Cobro Diciembre.pdf')
        self.assertEqual(message.attachment_ids, attachment)
