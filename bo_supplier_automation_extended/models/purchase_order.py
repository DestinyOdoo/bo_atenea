# -*- coding: utf-8 -*-

from odoo import _, api, fields, models

PORTAL_BILL_STATUS = [
    ('none', 'Without Document'),
    ('received', 'Received'),
    ('processed', 'Processed'),
    ('error', 'Error'),
]


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    portal_bill_log_id = fields.Many2one(
        'bo.supplier.automation.mail.log',
        compute='_compute_portal_bill_log',
        string='Portal Bill Log',
    )
    portal_bill_status = fields.Selection(
        selection=PORTAL_BILL_STATUS,
        compute='_compute_portal_bill_log',
        string='Portal Bill Status',
    )
    portal_bill_can_upload = fields.Boolean(
        compute='_compute_portal_bill_log',
        string='Portal Bill Can Upload',
    )
    portal_bill_fail_description = fields.Text(
        compute='_compute_portal_bill_log',
        string='Portal Bill Error Details',
    )
    supplier_document_log_ids = fields.One2many(
        'bo.supplier.automation.mail.log',
        'purchase_order_id',
        string='Document Submissions',
        copy=False,
    )

    @api.depends(
        'state',
        'partner_id',
        'supplier_document_log_ids',
        'supplier_document_log_ids.state',
    )
    def _compute_portal_bill_log(self):
        MailLog = self.env['bo.supplier.automation.mail.log'].sudo()
        for order in self:
            if not order.id:
                order.portal_bill_log_id = False
                order.portal_bill_status = 'none'
                order.portal_bill_can_upload = False
                order.portal_bill_fail_description = False
                continue
            logs = MailLog.search([
                ('purchase_order_id', '=', order.id),
            ], order='id desc')
            processed = logs.filtered(lambda log: log.state == 'processed')[:1]
            latest = logs[:1]
            log = processed or latest
            order.portal_bill_log_id = log
            order.portal_bill_fail_description = False
            order.portal_bill_can_upload = False
            if order.state not in ('purchase', 'done'):
                order.portal_bill_status = 'none'
                continue
            if processed:
                order.portal_bill_status = 'processed'
                continue
            if not latest:
                order.portal_bill_status = 'none'
                order.portal_bill_can_upload = True
                continue
            if latest.state == 'failed':
                order.portal_bill_status = 'error'
                order.portal_bill_fail_description = latest.fail_description
                order.portal_bill_can_upload = True
            elif latest.state in ('queued', 'processing', 'draft'):
                order.portal_bill_status = 'received'
            else:
                order.portal_bill_status = 'none'
                order.portal_bill_can_upload = True

    def _portal_bill_status_label(self):
        self.ensure_one()
        selection = self._fields['portal_bill_status']._description_selection(self.env)
        return dict(selection).get(
            self.portal_bill_status or 'none',
            _('Without Document'),
        )

    def _portal_smmlv_amount(self):
        """Legal monthly minimum wage used for social-security upload rules."""
        raw = self.env['ir.config_parameter'].sudo().get_param(
            'bo_supplier_automation.smmlv_amount',
            '1423500',
        )
        try:
            return float(raw or 0.0)
        except (TypeError, ValueError):
            return 1423500.0

    def _portal_requires_social_security_support(self):
        """True when the PO amount exceeds SMMLV (cuenta de cobro portal)."""
        self.ensure_one()
        amount = self.amount_total or self.amount_untaxed or 0.0
        return amount > self._portal_smmlv_amount()
