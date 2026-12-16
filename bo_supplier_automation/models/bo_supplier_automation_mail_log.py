# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models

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
            })
            if record._is_async_enabled():
                record._enqueue_for_processing()
            else:
                record._process_supplier_mail()
        return True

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
