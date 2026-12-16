# -*- coding: utf-8 -*-

import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class BoHiringInterviewComment(models.Model):
    _name = 'bo.hiring.interview.comment'
    _description = 'Hiring Interview Comment'
    _order = 'date desc, id desc'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
        ondelete='cascade',
        index=True,
    )
    interviewer_id = fields.Many2one(
        'res.users',
        string='Interviewer',
        required=True,
        default=lambda self: self.env.user,
        index=True,
    )
    date = fields.Datetime(
        string='Date',
        required=True,
        default=fields.Datetime.now,
    )
    comment = fields.Text(
        string='Feedback',
        required=True,
    )
    company_id = fields.Many2one(
        related='applicant_id.company_id',
        store=True,
        readonly=True,
    )

    @api.onchange('interviewer_id')
    def _onchange_interviewer_id(self):
        if self.interviewer_id and not self.date:
            self.date = fields.Datetime.now()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._bo_hiring_notify_configured_users()
        return records

    def write(self, vals):
        result = super().write(vals)
        if 'comment' in vals:
            self._bo_hiring_notify_configured_users()
        return result

    def _bo_hiring_feedback_mail_template(self):
        """Configured template or module default for interview feedback notify."""
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param(
            'bo_hiring_automation.interview_feedback_mail_template_id'
        )
        try:
            template_id = int(template_id) if template_id else 0
        except (TypeError, ValueError):
            template_id = 0
        template = self.env['mail.template'].browse(template_id).exists()
        if template and template.model != self._name:
            template = self.env['mail.template']
        if not template:
            template = self.env.ref(
                'bo_hiring_automation.mail_template_interview_feedback_notify',
                raise_if_not_found=False,
            )
        return template

    def _bo_hiring_feedback_notify_users(self):
        """Configured company users excluding the feedback author."""
        self.ensure_one()
        company = self.company_id or self.applicant_id.company_id or self.env.company
        users = company.bo_hiring_interview_feedback_user_ids.filtered(
            lambda user: user.active and not user.share
        )
        author = self.interviewer_id
        return users.filtered(
            lambda user: user != author and (user.email or user.partner_id.email)
        )

    def _bo_hiring_notify_configured_users(self):
        """Email configured users when interview feedback is added/updated."""
        if self.env.context.get('bo_hiring_skip_feedback_notify'):
            return
        template = self._bo_hiring_feedback_mail_template()
        if not template:
            _logger.warning(
                'Interview feedback notify skipped: mail template missing.'
            )
            return
        Mail = self.env['mail.mail'].sudo()
        for comment in self:
            if not (comment.comment or '').strip():
                continue
            recipients = comment._bo_hiring_feedback_notify_users()
            if not recipients:
                continue
            emails = []
            for user in recipients:
                email = (user.email_formatted or user.partner_id.email_formatted
                         or user.email or user.partner_id.email or '').strip()
                if email:
                    emails.append(email)
            if not emails:
                continue
            try:
                body = template._render_field('body_html', comment.ids)[comment.id]
                subject = template._render_field('subject', comment.ids)[comment.id]
                company = (
                    comment.company_id
                    or comment.applicant_id.company_id
                    or self.env.company
                )
                email_from = (
                    company.email_formatted
                    or self.env.user.email_formatted
                    or template.email_from
                )
                Mail.create({
                    'subject': subject or _('New interview feedback'),
                    'body_html': body or '',
                    'email_from': email_from,
                    'email_to': ','.join(emails),
                    'auto_delete': False,
                    'model': comment.applicant_id._name,
                    'res_id': comment.applicant_id.id,
                }).send()
                comment.applicant_id.sudo().message_post(
                    body=_(
                        'Interview feedback notification sent to: %(users)s'
                    ) % {
                        'users': ', '.join(recipients.mapped('display_name')),
                    },
                    subtype_xmlid='mail.mt_note',
                )
            except Exception:
                _logger.exception(
                    'Interview feedback notify failed for comment %s', comment.id,
                )
