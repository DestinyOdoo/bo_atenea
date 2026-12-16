# -*- coding: utf-8 -*-

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'bo_supplier_automation')
class TestBoSupplierAutomationMoveChange(TransactionCase):

    def setUp(self):
        super().setUp()
        self.mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'Change log test',
            'sender': 'contador@test.com',
            'state': 'processed',
        })
        journal = self.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        self.move = self.env['account.move'].with_context(
            bo_sa_skip_change_log=True,
        ).create({
            'move_type': 'in_invoice',
            'journal_id': journal.id,
            'mail_log_id': self.mail_log.id,
            'ref': 'CC-CHANGE-1',
        })

    def test_logs_header_change_once(self):
        Change = self.env['bo.supplier.automation.move.change']
        self.move.write({'ref': 'CC-CHANGE-2'})
        changes = Change.search([
            ('move_id', '=', self.move.id),
            ('field_name', '=', 'ref'),
        ])
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes.old_value, 'CC-CHANGE-1')
        self.assertEqual(changes.new_value, 'CC-CHANGE-2')

        self.move.write({'ref': 'CC-CHANGE-2'})
        self.assertEqual(Change.search_count([
            ('move_id', '=', self.move.id),
            ('field_name', '=', 'ref'),
        ]), 1)

        self.move.write({'ref': 'CC-CHANGE-1'})
        self.move.write({'ref': 'CC-CHANGE-2'})
        self.assertEqual(Change.search_count([
            ('move_id', '=', self.move.id),
            ('field_name', '=', 'ref'),
        ]), 2)

    def test_skips_changes_without_mail_log(self):
        journal = self.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        move = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'journal_id': journal.id,
            'ref': 'NO-LOG',
        })
        move.write({'ref': 'NO-LOG-2'})
        self.assertFalse(self.env['bo.supplier.automation.move.change'].search([
            ('move_id', '=', move.id),
        ]))

    def test_logs_invoice_line_tax_change(self):
        taxes = self.env['account.tax'].search([
            ('type_tax_use', '=', 'purchase'),
            ('company_id', '=', self.env.company.id),
        ], limit=2)
        if len(taxes) < 2:
            self.skipTest('Need two purchase taxes')
        product = self.env['product.product'].create({
            'name': 'Servicio bitácora',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 100.0,
        })
        self.move.write({
            'invoice_line_ids': [(0, 0, {
                'name': product.display_name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': 100.0,
                'tax_ids': [(6, 0, taxes[0].ids)],
            })],
        })
        line = self.move.invoice_line_ids.filtered(lambda rec: rec.product_id)
        self.assertTrue(line)
        Change = self.env['bo.supplier.automation.move.change']
        Change.search([('move_id', '=', self.move.id)]).unlink()
        line.write({'tax_ids': [(6, 0, taxes[1].ids)]})
        changes = Change.search([
            ('move_id', '=', self.move.id),
            ('field_name', '=', 'tax_ids'),
        ])
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes.section, 'line')
        self.assertIn(taxes[0].display_name, changes.old_value)
        self.assertIn(taxes[1].display_name, changes.new_value)

    def test_logs_product_change(self):
        product_a = self.env['product.product'].create({
            'name': 'Producto A bitácora',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 50.0,
        })
        product_b = self.env['product.product'].create({
            'name': 'Producto B bitácora',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 80.0,
        })
        self.move.write({
            'invoice_line_ids': [(0, 0, {
                'name': product_a.display_name,
                'product_id': product_a.id,
                'quantity': 1.0,
                'price_unit': 50.0,
            })],
        })
        line = self.move.invoice_line_ids.filtered(lambda rec: rec.product_id)
        self.assertTrue(line)
        Change = self.env['bo.supplier.automation.move.change']
        Change.search([('move_id', '=', self.move.id)]).unlink()
        line.write({'product_id': product_b.id})
        changes = Change.search([
            ('move_id', '=', self.move.id),
            ('field_name', '=', 'product_id'),
        ])
        self.assertEqual(len(changes), 1)
        self.assertIn(product_a.display_name, changes.old_value)
        self.assertIn(product_b.display_name, changes.new_value)

    def test_skips_customer_invoice(self):
        journal = self.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        if not journal:
            self.skipTest('Need a sales journal')
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'journal_id': journal.id,
            'mail_log_id': self.mail_log.id,
            'ref': 'CUST-1',
        })
        move.write({'ref': 'CUST-2'})
        self.assertFalse(self.env['bo.supplier.automation.move.change'].search([
            ('move_id', '=', move.id),
        ]))

    def test_confirm_from_manual_review(self):
        partner = self.env['res.partner'].create({
            'name': 'Proveedor revisión manual',
        })
        product = self.env['product.product'].create({
            'name': 'Servicio revisión',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 100.0,
        })
        self.move.write({
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {
                'name': product.display_name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': 100.0,
            })],
        })
        self.move.with_context(bo_sa_skip_change_log=True).write({
            'state': 'manual_review',
        })
        self.assertFalse(self.move.hide_post_button)
        self.move.action_post()
        self.assertEqual(self.move.state, 'posted')

    def test_send_to_manual_review_and_reset_to_draft(self):
        from odoo.exceptions import UserError

        group_send = self.env.ref(
            'bo_supplier_automation.group_bo_supplier_automation_send_manual_review'
        )
        group_reset = self.env.ref(
            'bo_supplier_automation.group_bo_supplier_automation_reset_draft'
        )
        self.env.user.groups_id = [(4, group_send.id), (4, group_reset.id)]

        mail_log = self.env['bo.supplier.automation.mail.log'].create({
            'name': 'State buttons log',
            'sender': 'proveedor@test.com',
            'state': 'processed',
        })
        self.move.with_context(bo_sa_skip_change_log=True).write({
            'mail_log_id': mail_log.id,
            'state': 'draft',
        })
        self.move.action_bo_sa_set_manual_review()
        self.assertEqual(self.move.state, 'manual_review')

        # With the reset group, Manual Review can return to Draft.
        self.move.action_bo_sa_reset_to_draft()
        self.assertEqual(self.move.state, 'draft')

        partner = self.env['res.partner'].create({'name': 'Proveedor reset draft'})
        product = self.env['product.product'].create({
            'name': 'Servicio reset',
            'type': 'service',
            'purchase_ok': True,
            'list_price': 50.0,
        })
        self.move.write({
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {
                'name': product.display_name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': 50.0,
            })],
        })
        self.move.action_post()
        self.assertEqual(self.move.state, 'posted')
        self.move.action_bo_sa_reset_to_draft()
        self.assertEqual(self.move.state, 'draft')

        # Without the reset group, posted -> draft is blocked (even without mail_log).
        self.env.user.groups_id = [(3, group_reset.id)]
        journal = self.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        other_move = self.env['account.move'].with_context(
            bo_sa_skip_change_log=True,
        ).create({
            'move_type': 'in_invoice',
            'journal_id': journal.id,
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {
                'name': product.display_name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': 25.0,
            })],
        })
        other_move.action_post()
        self.assertEqual(other_move.state, 'posted')
        with self.assertRaises(UserError):
            other_move.button_draft()
        with self.assertRaises(UserError):
            other_move.action_bo_sa_reset_to_draft()

        # Same restriction applies to customer invoices.
        sale_journal = self.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        customer = self.env['res.partner'].create({'name': 'Cliente reset draft'})
        customer_move = self.env['account.move'].with_context(
            bo_sa_skip_change_log=True,
        ).create({
            'move_type': 'out_invoice',
            'journal_id': sale_journal.id,
            'partner_id': customer.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {
                'name': product.display_name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': 40.0,
            })],
        })
        customer_move.action_post()
        self.assertEqual(customer_move.state, 'posted')
        with self.assertRaises(UserError):
            customer_move.button_draft()

        self.env.user.groups_id = [(3, group_send.id), (4, group_reset.id)]
        other_move.button_draft()
        self.assertEqual(other_move.state, 'draft')
        customer_move.button_draft()
        self.assertEqual(customer_move.state, 'draft')

        self.env.user.groups_id = [(3, group_send.id)]
        self.move.with_context(bo_sa_skip_change_log=True).write({'state': 'draft'})
        with self.assertRaises(UserError):
            self.move.action_bo_sa_set_manual_review()
