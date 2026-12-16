# -*- coding: utf-8 -*-

import base64
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.bo_supplier_automation.tests.test_processor import SAMPLE_UBL_XML


@tagged('post_install', '-at_install', 'bo_supplier_automation_extended')
class TestPortalPurchaseBill(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({'vat': '901000111'})
        ICP = cls.env['ir.config_parameter'].sudo()
        ICP.set_param('bo_supplier_automation.auto_dian_ack', 'False')
        ICP.set_param('bo_supplier_automation.async_enabled', 'False')
        ICP.set_param('bo_supplier_automation.auditor_enabled', 'False')
        ICP.set_param('bo_supplier_automation.gemini_api_key', False)
        journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', cls.company.id),
        ], limit=1)
        if journal:
            ICP.set_param(
                'bo_supplier_automation.invoice_journal_id',
                str(journal.id),
            )
            ICP.set_param(
                'bo_supplier_automation.default_journal_id',
                str(journal.id),
            )
        cls.partner = cls.env['res.partner'].create({
            'name': 'Proveedor Portal',
            'vat': '900123456',
            'supplier_rank': 1,
            'email': 'proveedor.portal@test.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Hosting Odoo',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 75000.0,
        })
        cls.MailLog = cls.env['bo.supplier.automation.mail.log']

    def _confirm_purchase_order(self, partner=None):
        partner = partner or self.partner
        order = self.env['purchase.order'].create({
            'partner_id': partner.id,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'name': self.product.display_name,
                'product_qty': 2.0,
                'product_uom': self.product.uom_id.id,
                'price_unit': 75000.0,
                'date_planned': fields.Datetime.now(),
            })],
        })
        order.button_confirm()
        return order

    def _xml_for_today(self, xml_content=SAMPLE_UBL_XML):
        today = fields.Date.context_today(self.env.user).isoformat().encode()
        return xml_content.replace(b'2026-05-15', today)

    def _attachment_vals(self, xml_content=None, name='invoice.xml'):
        xml_content = xml_content if xml_content is not None else self._xml_for_today()
        return [{
            'name': name,
            'datas': base64.b64encode(xml_content),
            'mimetype': 'application/xml',
        }]

    def test_rfq_cannot_upload_portal_bill(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'name': self.product.display_name,
                'product_qty': 1.0,
                'product_uom': self.product.uom_id.id,
                'price_unit': 1000.0,
                'date_planned': fields.Datetime.now(),
            })],
        })
        self.assertFalse(order.portal_bill_can_upload)
        self.assertEqual(order.portal_bill_status, 'none')
        with self.assertRaises(UserError):
            self.MailLog.create_from_portal_purchase(
                order, self._attachment_vals(),
            )

    def test_portal_upload_creates_bill_linked_to_purchase_order(self):
        order = self._confirm_purchase_order()
        self.assertTrue(order.portal_bill_can_upload)
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(log.source, 'portal')
        self.assertEqual(log.purchase_order_id, order)
        self.assertEqual(log.state, 'processed')
        self.assertTrue(log.invoice_id)
        self.assertEqual(log.invoice_id.state, 'manual_review')
        self.assertEqual(log.invoice_id.partner_id, self.partner)
        self.assertEqual(log.invoice_id.invoice_origin, order.name)
        self.assertTrue(log.invoice_id.invoice_line_ids.filtered(
            lambda line: line.purchase_line_id in order.order_line
        ))
        order.invalidate_recordset()
        order._compute_portal_bill_log()
        self.assertEqual(order.portal_bill_status, 'processed')
        self.assertFalse(order.portal_bill_can_upload)
        self.assertEqual(order._portal_bill_status_label(), 'Processed')

    def test_one_processed_bill_per_purchase_order(self):
        order = self._confirm_purchase_order()
        first = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(first.state, 'processed')
        other_xml = self._xml_for_today(SAMPLE_UBL_XML.replace(
            b'FV-TEST-001', b'FV-TEST-002',
        ).replace(
            b'abc123-cufe-test-uuid', b'cufe-portal-2',
        ))
        with self.assertRaises(UserError):
            self.MailLog.create_from_portal_purchase(
                order, self._attachment_vals(other_xml),
            )

    def test_vat_mismatch_fails(self):
        other_partner = self.env['res.partner'].create({
            'name': 'Otro Proveedor',
            'vat': '800111222',
            'supplier_rank': 1,
        })
        order = self._confirm_purchase_order(partner=other_partner)
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation.fail_reason_po_vat_mismatch',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(log.fail_reason_id, reason)
        self.assertFalse(log.invoice_id)
        order.invalidate_recordset()
        order._compute_portal_bill_log()
        self.assertEqual(order.portal_bill_status, 'error')
        self.assertTrue(order.portal_bill_can_upload)

    def test_failed_upload_allows_retry(self):
        order = self._confirm_purchase_order()
        bad_xml = self._xml_for_today(SAMPLE_UBL_XML.replace(
            b'<cbc:CompanyID>901000111</cbc:CompanyID>',
            b'<cbc:CompanyID>999999999</cbc:CompanyID>',
        ))
        failed = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(bad_xml),
        )
        self.assertEqual(failed.state, 'failed')
        self.assertFalse(failed.invoice_id)
        order.invalidate_recordset()
        order._compute_portal_bill_log()
        self.assertEqual(order.portal_bill_status, 'error')
        self.assertTrue(order.portal_bill_can_upload)
        self.assertEqual(order._portal_bill_status_label(), 'Error')

        retry = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(retry.state, 'processed')
        order.invalidate_recordset()
        order._compute_portal_bill_log()
        self.assertEqual(order.portal_bill_status, 'processed')
        self.assertIn(failed, order.supplier_document_log_ids)
        self.assertIn(retry, order.supplier_document_log_ids)
        self.assertEqual(len(order.supplier_document_log_ids), 2)
        self.assertFalse(order.portal_bill_can_upload)

    def test_queued_document_blocks_second_upload(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'bo_supplier_automation.async_enabled',
            'True',
        )
        order = self._confirm_purchase_order()
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(log.state, 'queued')
        order.invalidate_recordset()
        order._compute_portal_bill_log()
        self.assertEqual(order.portal_bill_status, 'received')
        self.assertFalse(order.portal_bill_can_upload)
        self.assertEqual(order._portal_bill_status_label(), 'Received')
        with self.assertRaises(UserError):
            self.MailLog.create_from_portal_purchase(
                order, self._attachment_vals(),
            )

    def test_tus_facturas_domain_lists_confirmed_purchase_orders(self):
        """Must not reuse sale's domain (state=sale), or the portal list is empty."""
        from odoo.addons.bo_supplier_automation_extended.controllers.portal import (
            SupplierPortalBills,
        )
        domain = SupplierPortalBills._tus_facturas_domain(SupplierPortalBills)
        self.assertEqual(domain, [('state', 'in', ('purchase', 'done'))])
        order = self._confirm_purchase_order()
        self.assertIn(order, self.env['purchase.order'].search(domain))
        rfq = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'name': self.product.display_name,
                'product_qty': 1.0,
                'product_uom': self.product.uom_id.id,
                'price_unit': 1000.0,
                'date_planned': fields.Datetime.now(),
            })],
        })
        self.assertNotIn(rfq, self.env['purchase.order'].search(domain))

    def test_portal_amount_mismatch_fails(self):
        order = self._confirm_purchase_order()
        order.order_line.write({'price_unit': 10000.0})
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation_extended.fail_reason_po_amount_mismatch',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(log.fail_reason_id, reason)
        self.assertFalse(log.invoice_id)
        self.assertIn('subtotal', (log.fail_description or '').lower())

    def test_portal_amount_mismatch_sends_rejection_email(self):
        self.partner.write({'email': 'proveedor.portal@test.com'})
        order = self._confirm_purchase_order()
        order.order_line.write({'price_unit': 10000.0})
        with patch(
            'odoo.addons.mail.models.mail_template.MailTemplate.send_mail',
            return_value=True,
        ) as mock_send:
            log = self.MailLog.create_from_portal_purchase(
                order, self._attachment_vals(),
            )
        self.assertEqual(log.state, 'failed')
        mock_send.assert_called()
        self.assertIn(order.id, mock_send.call_args.args)
        bodies = ' '.join(order.message_ids.mapped('body') or [])
        self.assertTrue(
            'Rejection' in bodies or 'rechaz' in bodies.lower(),
            'Expected rejection traceability note on the purchase order',
        )

    def test_gemini_fail_does_not_notify_supplier(self):
        order = self._confirm_purchase_order()
        from odoo.addons.bo_supplier_automation_extended.models.bo_supplier_automation_processor import (
            BoSupplierAutomationPortalProcessor,
        )
        log = self.MailLog.create({
            'name': 'Gemini fail',
            'sender': 'proveedor.portal@test.com',
            'state': 'queued',
            'source': 'portal',
            'purchase_order_id': order.id,
            'portal_partner_id': self.partner.id,
        })
        processor = BoSupplierAutomationPortalProcessor(self.env, log)
        with patch(
            'odoo.addons.mail.models.mail_template.MailTemplate.send_mail',
        ) as mock_send:
            processor._fail(
                'bo_supplier_automation.fail_reason_gemini_error',
                'Read timeout',
            )
        mock_send.assert_not_called()
        self.assertEqual(log.state, 'failed')

    def test_portal_date_not_current_month_fails(self):
        order = self._confirm_purchase_order()
        old_xml = SAMPLE_UBL_XML.replace(b'2026-05-15', b'2020-01-15')
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(old_xml),
        )
        self.assertEqual(log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation_extended.fail_reason_po_date_not_current_month',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(log.fail_reason_id, reason)
        self.assertFalse(log.invoice_id)

    def test_portal_product_mismatch_fails(self):
        other_product = self.env['product.product'].create({
            'name': 'Licencias Adobe Creative',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 75000.0,
        })
        self.product = other_product
        order = self._confirm_purchase_order()
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(),
        )
        self.assertEqual(log.state, 'failed')
        reason = self.env.ref(
            'bo_supplier_automation_extended.fail_reason_po_product_mismatch',
            raise_if_not_found=False,
        )
        if reason:
            self.assertEqual(log.fail_reason_id, reason)
        self.assertFalse(log.invoice_id)

    def test_portal_company_mismatch_fails(self):
        order = self._confirm_purchase_order()
        other_company_xml = self._xml_for_today(SAMPLE_UBL_XML.replace(
            b'<cbc:CompanyID>901000111</cbc:CompanyID>',
            b'<cbc:CompanyID>888777666</cbc:CompanyID>',
        ))
        log = self.MailLog.create_from_portal_purchase(
            order, self._attachment_vals(other_company_xml),
        )
        self.assertEqual(log.state, 'failed')
        self.assertFalse(log.invoice_id)
