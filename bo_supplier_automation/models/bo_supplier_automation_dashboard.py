# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import _, api, fields, models


class BoSupplierAutomationDashboard(models.TransientModel):
    _name = 'bo.supplier.automation.dashboard'
    _description = 'Supplier Automation KPI Dashboard'

    date_from = fields.Date(
        string='From',
        default=lambda self: fields.Date.today().replace(day=1),
    )
    date_to = fields.Date(
        string='To',
        default=fields.Date.today,
    )

    count_total = fields.Integer(compute='_compute_kpis')
    count_queued = fields.Integer(compute='_compute_kpis')
    count_processing = fields.Integer(compute='_compute_kpis')
    count_processed = fields.Integer(compute='_compute_kpis')
    count_failed = fields.Integer(compute='_compute_kpis')
    count_manual_review = fields.Integer(compute='_compute_kpis')
    success_rate = fields.Float(
        string='Success Rate (%)',
        compute='_compute_kpis',
        digits=(16, 2),
    )
    total_gemini_cost = fields.Float(
        string='Gemini Estimated Cost',
        compute='_compute_kpis',
        digits=(16, 6),
    )
    total_gemini_tokens = fields.Integer(compute='_compute_kpis')
    avg_processing_seconds = fields.Float(
        string='Avg. Processing Time (s)',
        compute='_compute_kpis',
        digits=(16, 2),
    )
    count_dian_ack_failed = fields.Integer(compute='_compute_kpis')
    top_fail_reason_id = fields.Many2one(
        'bo.supplier.automation.mail.fail.reason',
        compute='_compute_kpis',
    )
    top_fail_reason_count = fields.Integer(compute='_compute_kpis')

    @api.depends('date_from', 'date_to')
    def _compute_kpis(self):
        MailLog = self.env['bo.supplier.automation.mail.log'].sudo()
        GeminiLog = self.env['bo.supplier.automation.gemini.api.log'].sudo()
        Move = self.env['account.move'].sudo()
        today = fields.Date.today()

        for record in self:
            date_from = record.date_from or today.replace(day=1)
            date_to = record.date_to or today
            dt_from = fields.Datetime.to_datetime(date_from)
            dt_to = fields.Datetime.to_datetime(date_to) + timedelta(days=1)

            period_domain = [
                ('date_received', '>=', dt_from),
                ('date_received', '<', dt_to),
            ]
            logs = MailLog.search(period_domain)
            finished = logs.filtered(
                lambda log: log.state in ('processed', 'failed')
            )

            record.count_total = len(logs)
            record.count_queued = MailLog.search_count([
                ('state', 'in', ('queued', 'draft')),
            ])
            record.count_processing = MailLog.search_count([
                ('state', '=', 'processing'),
            ])
            record.count_processed = len(logs.filtered(
                lambda log: log.state == 'processed',
            ))
            record.count_failed = len(logs.filtered(
                lambda log: log.state == 'failed',
            ))

            done_count = record.count_processed + record.count_failed
            record.success_rate = (
                (record.count_processed / done_count * 100.0)
                if done_count else 0.0
            )

            gemini_logs = GeminiLog.search([
                ('date', '>=', dt_from),
                ('date', '<', dt_to),
            ])
            record.total_gemini_cost = sum(
                gemini_logs.mapped('estimated_cost')
            )
            record.total_gemini_tokens = sum(
                gemini_logs.mapped('tokens_used')
            )

            durations = []
            for log in finished.filtered(
                lambda item: item.processing_started and item.processing_finished
            ):
                delta = log.processing_finished - log.processing_started
                durations.append(delta.total_seconds())
            record.avg_processing_seconds = (
                sum(durations) / len(durations) if durations else 0.0
            )

            record.count_manual_review = Move.search_count([
                ('state', '=', 'manual_review'),
                ('mail_log_id', '!=', False),
            ])

            if 'dian_ack_state' in Move._fields:
                record.count_dian_ack_failed = Move.search_count([
                    ('dian_ack_state', '=', 'failed'),
                    ('mail_log_id', '!=', False),
                ])
            else:
                record.count_dian_ack_failed = 0

            fail_groups = MailLog.read_group(
                domain=period_domain + [('state', '=', 'failed')],
                fields=['fail_reason_id'],
                groupby=['fail_reason_id'],
                orderby='fail_reason_id_count desc',
                limit=1,
            )
            if fail_groups and fail_groups[0].get('fail_reason_id'):
                record.top_fail_reason_id = fail_groups[0]['fail_reason_id'][0]
                record.top_fail_reason_count = fail_groups[0][
                    'fail_reason_id_count'
                ]
            else:
                record.top_fail_reason_id = False
                record.top_fail_reason_count = 0

    def action_refresh(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Dashboard'),
            'res_model': 'bo.supplier.automation.dashboard',
            'view_mode': 'form',
            'target': 'current',
            'res_id': self.id,
        }

    @api.model
    def action_open_dashboard(self):
        record = self.create({})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Dashboard'),
            'res_model': 'bo.supplier.automation.dashboard',
            'view_mode': 'form',
            'target': 'current',
            'res_id': record.id,
        }

    def action_open_queued(self):
        return self._open_mail_logs([
            ('state', 'in', ('queued', 'draft')),
        ])

    def action_open_processed(self):
        return self._open_mail_logs([('state', '=', 'processed')])

    def action_open_failed(self):
        return self._open_mail_logs([('state', '=', 'failed')])

    def action_open_manual_review(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pending Manual Review'),
            'res_model': 'account.move',
            'view_mode': 'tree,form',
            'domain': [
                ('state', '=', 'manual_review'),
                ('mail_log_id', '!=', False),
            ],
        }

    def _open_mail_logs(self, extra_domain):
        domain = []
        if self.date_from:
            domain.append(('date_received', '>=', fields.Datetime.to_datetime(
                self.date_from,
            )))
        if self.date_to:
            domain.append(('date_received', '<', fields.Datetime.to_datetime(
                self.date_to,
            ) + timedelta(days=1)))
        domain.extend(extra_domain)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Mail Logs'),
            'res_model': 'bo.supplier.automation.mail.log',
            'view_mode': 'tree,form',
            'domain': domain,
        }
