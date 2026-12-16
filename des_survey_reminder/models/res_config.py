# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    survey_feedback_reminder = fields.Integer(
        string='Survey Feedback Reminder',
        help='Number of days to send a reminder for survey feedback',
        config_parameter='des_survey_reminder.survey_feedback_reminder',
    )
    completed_survey_mail_template_id = fields.Many2one(
        'mail.template',
        string='Completed Survey Email Template',
        domain="[('model', '=', 'res.partner')]",
        help='Mail template used when sending a completed survey to a contact. '
             'You can edit it under Settings → Technical → Email → Templates.',
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param(
            'des_survey_reminder.completed_survey_mail_template_id',
        )
        template = self.env['mail.template']
        if template_id and template_id.isdigit():
            template = template.browse(int(template_id)).exists()
        if not template:
            template = self.env.ref(
                'des_survey_reminder.partner_completed_survey_email',
                raise_if_not_found=False,
            ) or template
        res['completed_survey_mail_template_id'] = template.id if template else False
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'des_survey_reminder.completed_survey_mail_template_id',
            self.completed_survey_mail_template_id.id or '',
        )
