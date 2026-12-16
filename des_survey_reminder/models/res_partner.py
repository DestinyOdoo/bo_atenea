import html

from markupsafe import Markup

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta
from werkzeug.urls import url_join


class ResPartner(models.Model):
    _inherit = 'res.partner'

    enable_survey_feedback = fields.Boolean(
        string='Survey Feedback',
        help='If checked, periodic survey feedback will be sent'
    )

    survey_template_id = fields.Many2one(
        'survey.survey',
        string='Survey Template',
        domain=[('is_time_limited', '=', False), ('active', '=', True)],  # Changed to active
        help='Survey to be sent periodically'
    )

    last_survey_sent_date = fields.Date(
        string='Last Survey Sent Date',
        readonly=True,
        tracking=True
    )

    survey_count = fields.Integer(compute='_compute_survey_count')

    survey_user_input_id = fields.Many2one(
        'survey.user_input',
        string='Completed Survey to Send',
        domain=[('state', '=', 'done')],
        help='Assign a completed survey to send automatically to this contact'
    )

    @api.model
    def _get_completed_survey_mail_template(self):
        """Return configured completed-survey mail.template (or module default)."""
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param(
            'des_survey_reminder.completed_survey_mail_template_id',
        )
        template = self.env['mail.template']
        if template_id and str(template_id).isdigit():
            template = template.browse(int(template_id)).exists()
        if not template:
            template = self.env.ref(
                'des_survey_reminder.partner_completed_survey_email',
                raise_if_not_found=False,
            ) or self.env['mail.template']
        return template


    @api.model_create_multi
    def create(self, vals):
        """Override create to send survey when creating partner with survey enabled"""
        partner = super().create(vals)
        if partner.enable_survey_feedback and partner.survey_template_id and partner.email:
            if partner.survey_template_id.active:  # Check if survey is active
                partner._send_survey_email()
            else:
                partner.message_post(
                    body=f"Survey '{partner.survey_template_id.title}' is not active",
                    message_type='notification',
                    subtype_xmlid='mail.mt_note'
                )
        if partner.survey_user_input_id and partner.email:
            partner._send_completed_survey_email()
        return partner

    def write(self, vals):
        """Override write to send survey when enabling feedback or changing template"""
        result = super().write(vals)

        # Check if relevant fields were changed
        if 'enable_survey_feedback' in vals or 'survey_template_id' in vals or 'email' in vals:
            for partner in self:
                if partner.enable_survey_feedback and partner.survey_template_id and partner.email:
                    if partner.survey_template_id.active:  # Check if survey is active
                        partner._send_survey_email()
                    else:
                        partner.message_post(
                            body=f"Survey '{partner.survey_template_id.title}' is not active",
                            message_type='notification',
                            subtype_xmlid='mail.mt_note'
                        )
        if 'survey_user_input_id' in vals:
            for partner in self:
                if partner.survey_user_input_id and partner.email:
                    partner._send_completed_survey_email()

        return result

    def _send_survey_email(self):
        """Helper method to send survey email"""
        self.ensure_one()

        try:
            # Check if survey is active before proceeding
            if not self.survey_template_id.active:
                self.message_post(
                    body=f"Cannot send survey: '{self.survey_template_id.title}' is not active",
                    message_type='notification',
                    subtype_xmlid='mail.mt_note'
                )
                return False

            current_date = fields.Date.today()

            # Create survey user input
            survey_user_input = self.env['survey.user_input'].create({
                'survey_id': self.survey_template_id.id,
                'partner_id': self.id,
                'email': self.email,
                'deadline': current_date + relativedelta(days=30)  # Default 30 days
            })

            # Generate survey URL
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            survey_url = url_join(base_url, f"/survey/start/{self.survey_template_id.access_token}")

            # Prepare email context
            email_context = {
                'base_url': base_url,
                'object': self,
                'survey_name': self.survey_template_id.title,
                'survey_url': survey_url,
                'deadline': survey_user_input.deadline.strftime('%Y-%m-%d'),
                'year': current_date.year,
            }

            # Get and send email template
            email_template = self.env.ref('des_survey_reminder.partner_survey_invitation_email')
            email_template.with_context(**email_context).send_mail(
                self.id,
                force_send=True
            )

            # Update last survey sent date
            self.last_survey_sent_date = current_date

            # Log success in chatter
            self.message_post(
                body=f"Survey '{self.survey_template_id.title}' sent successfully",
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )

            return True

        except Exception as error:
            # Log error in chatter
            self.message_post(
                body=f"Failed to send survey: {str(error)}",
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )
            return False

    def action_send_completed_survey(self):
        """Send completed survey to contact. Button action."""
        self.ensure_one()
        if not self.survey_user_input_id:
            return
        if not self.email:
            return
        self._send_completed_survey_email()

    def _send_completed_survey_email(self, user_input=None):
        """Send completed survey (answers) to partner using configurable mail.template."""
        self.ensure_one()
        user_input = user_input or self.survey_user_input_id
        if not user_input or user_input.state != 'done':
            return False

        if not (self.email or '').strip():
            self.message_post(
                body=_("Cannot send completed survey: contact has no email address."),
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )
            return False

        try:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            print_url = url_join(
                base_url,
                f"/survey/print/{user_input.survey_id.access_token}?answer_token={user_input.access_token}"
            )

            answers_html_parts = []
            for line in user_input.user_input_line_ids.sorted('question_sequence'):
                question_title = line.question_id.title or ''
                if line.skipped:
                    answer_text = _('Skipped')
                elif line.answer_type == 'char_box':
                    answer_text = line.value_char_box or ''
                elif line.answer_type == 'text_box':
                    answer_text = line.value_text_box or ''
                elif line.answer_type == 'numerical_box':
                    answer_text = str(line.value_numerical_box) if line.value_numerical_box is not False else ''
                elif line.answer_type == 'date':
                    answer_text = fields.Date.to_string(line.value_date) if line.value_date else ''
                elif line.answer_type == 'datetime':
                    answer_text = fields.Datetime.to_string(line.value_datetime) if line.value_datetime else ''
                elif line.answer_type == 'suggestion':
                    answer_text = line.suggested_answer_id.value or ''
                    if line.matrix_row_id:
                        answer_text = f"{line.matrix_row_id.value}: {answer_text}"
                else:
                    answer_text = ''
                if question_title or answer_text:
                    answers_html_parts.append(
                        f'<tr><td style="padding:8px;border-bottom:1px solid #eee;">'
                        f'<strong>{html.escape(question_title)}</strong></td>'
                        f'<td style="padding:8px;border-bottom:1px solid #eee;">{html.escape(str(answer_text))}</td></tr>'
                    )

            answers_html = (
                f'<table style="width:100%;border-collapse:collapse;">'
                f'{"".join(answers_html_parts)}</table>'
                if answers_html_parts else '<p>—</p>'
            )

            survey_name = user_input.survey_id.title or _('Survey')
            year = fields.Date.today().year
            score_total = user_input.scoring_total if user_input.scoring_total is not False else 0.0
            if score_total == int(score_total):
                survey_score = str(int(score_total))
            else:
                survey_score = '%.2f' % score_total
            template = self._get_completed_survey_mail_template()
            if not template:
                raise UserError(_(
                    'No completed survey email template is configured. '
                    'Set one in Settings → Survey Feedback Reminder.'
                ))

            # Send email and post the same content on the contact chatter
            self.with_context(
                survey_name=survey_name,
                survey_answers_html=Markup(answers_html),
                survey_print_url=print_url,
                survey_score=survey_score,
                year=year,
            ).message_post_with_source(
                template,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
            return True

        except UserError:
            raise
        except Exception as error:
            self.message_post(
                body=_("Failed to send completed survey: %s") % str(error),
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )
            return False

    def _compute_survey_count(self):
        for partner in self:
            partner.survey_count = self.env['survey.user_input'].search_count([
                ('partner_id', '=', partner.id)
            ])

    def action_view_surveys(self):
        self.ensure_one()
        return {
            'name': 'Surveys',
            'type': 'ir.actions.act_window',
            'res_model': 'survey.user_input',
            'view_mode': 'tree,form',
            'domain': [('partner_id', '=', self.id)],
        }

    def send_periodic_survey(self):
        """
        Automated method to send surveys to partners
        who have survey feedback enabled.
        """
        # Get the reminder days from configuration parameters
        reminder_days = int(
            self.env['ir.config_parameter']
            .sudo()
            .get_param(
                'des_survey_reminder.survey_feedback_reminder',
            )
        )

        # Current date
        current_date = fields.Date.today()

        # Find eligible partners with active surveys
        eligible_partners = self.search([
            ('enable_survey_feedback', '=', True),
            ('email', '!=', False),
            ('survey_template_id', '!=', False),
            ('survey_template_id.active', '=', True),  # Changed to active
            '|',
            ('last_survey_sent_date', '=', False),
            ('last_survey_sent_date', '<=', current_date - relativedelta(days=reminder_days))
        ])

        for partner in eligible_partners:
            partner._send_survey_email()

        return True
