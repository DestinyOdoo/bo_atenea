# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bo_hiring_linkedin_access_token = fields.Char(
        string='LinkedIn Access Token',
        config_parameter='bo_hiring_automation.linkedin_access_token',
        groups='bo_hiring_automation.group_bo_hiring_manager',
    )
    bo_hiring_linkedin_author_urn = fields.Char(
        string='LinkedIn Author URN',
        config_parameter='bo_hiring_automation.linkedin_author_urn',
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Person or organization URN, for example urn:li:organization:123.',
    )
    bo_hiring_interview_mail_template_id = fields.Many2one(
        'mail.template',
        string='Interview Invitation',
        config_parameter='bo_hiring_automation.interview_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter when an interview is scheduled. The message is kept.',
    )
    bo_hiring_thanks_mail_template_id = fields.Many2one(
        'mail.template',
        string='Thanks for Participating',
        config_parameter='bo_hiring_automation.thanks_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter when a single vacancy is filled. The message is kept.',
    )
    bo_hiring_novelty_created_mail_template_id = fields.Many2one(
        'mail.template',
        string='Hiring Request Created',
        config_parameter='bo_hiring_automation.novelty_created_mail_template_id',
        domain="[('model', '=', 'hr.novelty')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the hiring request chatter when it is created. The message is kept.',
    )
    bo_hiring_novelty_blocked_mail_template_id = fields.Many2one(
        'mail.template',
        string='Could Not Generate',
        config_parameter='bo_hiring_automation.novelty_blocked_mail_template_id',
        domain="[('model', '=', 'hr.novelty')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the hiring request chatter when it cannot be generated. The message is kept.',
    )
    bo_hiring_rejection_mail_template_id = fields.Many2one(
        'mail.template',
        string='Not Selected',
        config_parameter='bo_hiring_automation.rejection_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter after the tone review. The message is kept.',
    )
    bo_hiring_survey_mail_template_id = fields.Many2one(
        'mail.template',
        string='Survey Invitation',
        config_parameter='bo_hiring_automation.survey_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter with the survey link when '
             'the applicant is Chosen / Send Survey. The message is kept.',
    )
    bo_hiring_chosen_feedback_mail_template_id = fields.Many2one(
        'mail.template',
        string='Chosen feedback',
        config_parameter='bo_hiring_automation.chosen_feedback_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter when Chosen feedback is sent. '
             'The message is kept.',
    )
    bo_hiring_feedback_mail_template_id = fields.Many2one(
        'mail.template',
        string='Feedback',
        config_parameter='bo_hiring_automation.feedback_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter when the approved feedback is sent. The message is kept.',
    )
    bo_hiring_applicant_onboarding_mail_template_id = fields.Many2one(
        'mail.template',
        string='Applicant Onboarding',
        config_parameter='bo_hiring_automation.applicant_onboarding_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the applicant chatter with the onboarding pack. The message is kept.',
    )
    bo_hiring_employee_onboarding_mail_template_id = fields.Many2one(
        'mail.template',
        string='Employee Onboarding',
        config_parameter='bo_hiring_automation.employee_onboarding_mail_template_id',
        domain="[('model', '=', 'hr.employee')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email posted on the employee chatter with the onboarding pack. The message is kept.',
    )
    bo_hiring_auto_prepare_offer = fields.Boolean(
        string='Prepare offer automatically',
        config_parameter='bo_hiring_automation.auto_prepare_offer',
        default=False,
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='When enabled, a suitable Tendisk survey result prepares the offer '
             'automatically. When disabled, an administrator must use Prepare Offer.',
    )
    bo_hiring_sign_template_id = fields.Many2one(
        'sign.template',
        string='Offer Sign Template',
        config_parameter='bo_hiring_automation.sign_template_id',
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Optional. Leave empty to build the Destiny offer letter Sign template. '
             'Select another Sign template only to override that document.',
    )
    bo_hiring_offer_sign_mail_template_id = fields.Many2one(
        'mail.template',
        string='Offer Signature Invitation',
        config_parameter='bo_hiring_automation.offer_sign_mail_template_id',
        domain="[('model', '=', 'hr.applicant')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='General email with the Odoo Sign link for the offer. '
             'Does not include the offer letter text.',
    )
    bo_hiring_interview_feedback_user_ids = fields.Many2many(
        related='company_id.bo_hiring_interview_feedback_user_ids',
        readonly=False,
        string='Interview feedback notify users',
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Users notified when interview feedback is added. '
             'If the author is in this list, they are skipped.',
    )
    bo_hiring_interview_feedback_mail_template_id = fields.Many2one(
        'mail.template',
        string='Interview feedback notification',
        config_parameter='bo_hiring_automation.interview_feedback_mail_template_id',
        domain="[('model', '=', 'bo.hiring.interview.comment')]",
        groups='bo_hiring_automation.group_bo_hiring_manager',
        help='Email sent to the configured users when interview feedback is added.',
    )
