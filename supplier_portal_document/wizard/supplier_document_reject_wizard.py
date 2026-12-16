# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class SupplierDocumentRejectWizard(models.TransientModel):
    _name = 'supplier.document.reject.wizard'
    _description = 'Supplier Document Reject Wizard'

    document_line_id = fields.Many2one(
        'supplier.document.line',
        string='Document',
        required=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        related='document_line_id.partner_id',
        string='Supplier',
    )
    document_type_id = fields.Many2one(
        related='document_line_id.document_type_id',
        string='Document Type',
    )
    rejection_reason = fields.Text(
        string='Rejection Reason',
        required=True,
    )

    def action_confirm_reject(self):
        self.ensure_one()
        reason = (self.rejection_reason or '').strip()
        if not reason:
            raise UserError(_('Please enter a rejection reason.'))

        line = self.document_line_id
        line.action_reject_with_reason(reason)
        return {'type': 'ir.actions.act_window_close'}
