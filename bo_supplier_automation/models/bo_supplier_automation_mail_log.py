# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .bo_supplier_automation_processor import BoSupplierAutomationProcessor

_logger = logging.getLogger(__name__)


class BoSupplierAutomationMailLog(models.Model):
    _name = 'bo.supplier.automation.mail.log'
    _description = 'Supplier Mail Audit Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_received desc, id desc'

    name = fields.Char(
        string='Subject',
        required=True,
        tracking=True,
    )
    sender = fields.Char(
        string='Sender',
        tracking=True,
    )
    date_received = fields.Datetime(
        string='Date Received',
        default=fields.Datetime.now,
        required=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        tracking=True,
    )
    force_company_id = fields.Many2one(
        'res.company',
        string='Forzar empresa',
        tracking=True,
        help='If set, the vendor bill is created for this company even when the '
             'PDF/XML shows another receiver (e.g. Destiny CO on the invoice but '
             'Destiny US here). Also used when the email has no "Empresa:" line. '
             'Reprocess after selecting it.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Pending'),
            ('queued', 'Queued'),
            ('processing', 'Processing'),
            ('processed', 'Processed'),
            ('failed', 'Not Processed'),
        ],
        string='Status',
        default='queued',
        required=True,
        tracking=True,
        index=True,
    )
    fail_reason_id = fields.Many2one(
        'bo.supplier.automation.mail.fail.reason',
        string='Fail Reason',
        tracking=True,
    )
    fail_description = fields.Text(
        string='Fail Description',
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Vendor Bill',
        copy=False,
        tracking=True,
    )
    document_kind = fields.Selection(
        selection=[
            ('invoice', 'Invoice'),
            ('support_document', 'Support Document'),
        ],
        string='Document Kind',
        copy=False,
        tracking=True,
        help='Classification returned by AI/XML used to select the purchase journal.',
    )
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'bo_sa_mail_log_attachment_rel',
        'mail_log_id',
        'attachment_id',
        string='Attachments',
    )
    gemini_log_ids = fields.One2many(
        'bo.supplier.automation.gemini.api.log',
        'mail_log_id',
        string='Gemini API Logs',
    )
    gemini_log_count = fields.Integer(
        compute='_compute_gemini_log_count',
    )
    processing_started = fields.Datetime(
        string='Processing Started',
        readonly=True,
        copy=False,
    )
    processing_finished = fields.Datetime(
        string='Processing Finished',
        readonly=True,
        copy=False,
    )
    dian_ack_state = fields.Selection(
        selection=[
            ('not_applicable', 'Not Applicable'),
            ('pending', 'Pending'),
            ('success', 'Success'),
            ('failed', 'Failed'),
            ('skipped', 'Skipped'),
        ],
        string='DIAN Acknowledgment',
        default='not_applicable',
        readonly=True,
        copy=False,
    )
    fiscal_analysis = fields.Text(
        string='Tax Expert Analysis',
        copy=False,
        readonly=True,
    )
    auditor_review_state = fields.Selection(
        selection=[
            ('not_run', 'Not Run'),
            ('ok', 'OK'),
            ('observaciones', 'Observations'),
            ('error', 'Error'),
        ],
        string='Auditor Review',
        default='not_run',
        copy=False,
        tracking=True,
    )
    auditor_notes = fields.Text(
        string='Auditor Verification Notes',
        copy=False,
    )
    source = fields.Selection(
        selection=[
            ('email', 'Email'),
            ('portal', 'Supplier Portal'),
        ],
        string='Source',
        default='email',
        required=True,
        index=True,
        copy=False,
    )
    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        copy=False,
        index=True,
        ondelete='set null',
    )
    portal_partner_id = fields.Many2one(
        'res.partner',
        string='Portal Supplier',
        copy=False,
        index=True,
        ondelete='set null',
    )

    @api.depends('gemini_log_ids')
    def _compute_gemini_log_count(self):
        for record in self:
            record.gemini_log_count = len(record.gemini_log_ids)

    @api.model
    def _is_async_enabled(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'bo_supplier_automation.async_enabled',
            'True',
        ) == 'True'

    def _sync_attachments_from_mail(self):
        """Link attachments posted on chatter messages to the mail log."""
        Attachment = self.env['ir.attachment'].sudo()
        for record in self:
            attachment_ids = set(record.attachment_ids.ids)
            attachment_ids.update(Attachment.search([
                ('res_model', '=', record._name),
                ('res_id', '=', record.id),
            ]).ids)
            for message in record.message_ids:
                attachment_ids.update(message.attachment_ids.ids)
                attachment_ids.update(Attachment.search([
                    ('res_model', '=', 'mail.message'),
                    ('res_id', '=', message.id),
                ]).ids)
            if attachment_ids != set(record.attachment_ids.ids):
                record.write({
                    'attachment_ids': [(6, 0, list(attachment_ids))],
                })
        return self.mapped('attachment_ids')

    @api.model
    def _get_queue_batch_size(self):
        batch_size = int(self.env['ir.config_parameter'].sudo().get_param(
            'bo_supplier_automation.queue_batch_size',
            '5',
        ))
        return max(1, min(batch_size, 20))

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        custom_values = dict(custom_values or {})
        custom_values.setdefault(
            'name',
            msg_dict.get('subject') or _('No Subject'),
        )
        custom_values.setdefault('sender', msg_dict.get('email_from'))
        custom_values.setdefault('date_received', fields.Datetime.now())
        custom_values.setdefault('state', 'queued')
        record = super().message_new(msg_dict, custom_values=custom_values)
        attachment_ids = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', record._name),
            ('res_id', '=', record.id),
        ]).ids
        if attachment_ids:
            record.write({'attachment_ids': [(6, 0, attachment_ids)]})
        if record._is_async_enabled():
            record._enqueue_for_processing()
        else:
            record._process_supplier_mail()
        return record

    def _enqueue_for_processing(self):
        for record in self:
            if record.state in ('draft', 'queued'):
                record.write({'state': 'queued'})

    def _process_supplier_mail(self):
        for record in self:
            if record.state == 'processing':
                continue
            record._sync_attachments_from_mail()
            record.write({
                'state': 'processing',
                'processing_started': fields.Datetime.now(),
                'processing_finished': False,
                'fail_reason_id': False,
                'fail_description': False,
            })
            try:
                BoSupplierAutomationProcessor(record.env, record).process()
            except Exception as exc:
                _logger.exception(
                    'Supplier automation failed for mail log %s', record.id,
                )
                reason = record.env.ref(
                    'bo_supplier_automation.fail_reason_gemini_error',
                    raise_if_not_found=False,
                )
                record.write({
                    'state': 'failed',
                    'processing_finished': fields.Datetime.now(),
                    'fail_reason_id': reason.id if reason else False,
                    'fail_description': str(exc),
                })

    @api.model
    def _cron_process_mail_queue(self):
        batch_size = self._get_queue_batch_size()
        pending = self.search([
            ('state', 'in', ('queued', 'draft')),
        ], order='date_received asc, id asc', limit=batch_size)
        if not pending:
            return
        _logger.info(
            'Processing supplier mail queue: %s record(s)', len(pending),
        )
        pending._process_supplier_mail()

    def action_reprocess(self):
        for record in self:
            record.write({
                'state': 'queued',
                'fail_reason_id': False,
                'fail_description': False,
                'processing_started': False,
                'processing_finished': False,
                'dian_ack_state': 'not_applicable',
                'fiscal_analysis': False,
                'auditor_review_state': 'not_run',
                'auditor_notes': False,
            })
            if record._is_async_enabled():
                record._enqueue_for_processing()
            else:
                record._process_supplier_mail()
        return True

    @api.model
    def create_from_portal_purchase(self, purchase_order, attachment_vals_list, user=None):
        """Create a queued/processed log from a supplier portal upload tied to a PO."""
        purchase_order.ensure_one()
        if purchase_order.state not in ('purchase', 'done'):
            raise UserError(_(
                'Only confirmed purchase orders accept a vendor bill '
                'or support document.'
            ))
        blocking = self.sudo().search([
            ('purchase_order_id', '=', purchase_order.id),
            ('state', 'in', ('processed', 'queued', 'processing', 'draft')),
        ], limit=1)
        if blocking:
            if blocking.state == 'processed':
                raise UserError(_(
                    'Purchase order %s already has a processed vendor bill '
                    'or support document.'
                ) % purchase_order.name)
            raise UserError(_(
                'A document for purchase order %s is already being processed.'
            ) % purchase_order.name)
        if not attachment_vals_list:
            raise UserError(_(
                'Please attach an XML, PDF, ZIP, image, TXT or Word file.'
            ))
        Attachment = self.env['ir.attachment'].sudo()
        user = user or self.env.user
        partner = (
            user.partner_id.commercial_partner_id
            or purchase_order.partner_id.commercial_partner_id
        )
        log = self.sudo().create({
            'name': _('Portal bill for %s') % purchase_order.name,
            'sender': user.email or partner.email or partner.name,
            'state': 'queued',
            'source': 'portal',
            'purchase_order_id': purchase_order.id,
            'portal_partner_id': partner.id,
            'company_id': purchase_order.company_id.id,
        })
        attachments = Attachment
        for vals in attachment_vals_list:
            attachments |= Attachment.create({
                'name': vals.get('name') or 'document',
                'datas': vals.get('datas'),
                'mimetype': vals.get('mimetype') or 'application/octet-stream',
                'description': vals.get('description') or False,
                'res_model': log._name,
                'res_id': log.id,
            })
        if attachments:
            log.write({'attachment_ids': [(6, 0, attachments.ids)]})
        if log._is_async_enabled():
            log._enqueue_for_processing()
        else:
            log._process_supplier_mail()
        return log

    def action_open_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Vendor Bill'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
        }

    def action_open_gemini_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Gemini API Logs'),
            'res_model': 'bo.supplier.automation.gemini.api.log',
            'view_mode': 'tree,form',
            'domain': [('mail_log_id', '=', self.id)],
            'context': {'default_mail_log_id': self.id},
        }
