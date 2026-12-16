import html

from odoo import models, fields, api, _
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
        """Send completed survey (answers) to partner. Optional user_input for external callers."""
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

            # Build answers HTML from user_input_line_ids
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

            company = self.company_id or self.env.company
            survey_name = user_input.survey_id.title or 'Survey'
            year = fields.Date.today().year
            email_from = (company.email or self.env.user.email or '').strip()
            if not email_from:
                self.message_post(
                    body=_("Cannot send: no sender email (configure company or user email)."),
                    message_type='notification',
                    subtype_xmlid='mail.mt_note'
                )
                return False

            body_html = self._render_completed_survey_body(
                survey_name=survey_name,
                survey_answers_html=answers_html,
                survey_print_url=print_url,
                year=year,
                company=company,
            )

            MailMail = self.env['mail.mail'].sudo()
            mail_vals = {
                'model': self._name,
                'res_id': self.id,
                'email_from': email_from,
                'email_to': self.email,
                'subject': _('Survey Results: %s') % survey_name,
                'body_html': body_html,
                'auto_delete': False,
            }
            mail = MailMail.create(mail_vals)
            mail.send()

            self.message_post(
                body=_("Completed survey '%s' sent successfully") % survey_name,
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )
            return True

        except Exception as error:
            self.message_post(
                body=_("Failed to send completed survey: %s") % str(error),
                message_type='notification',
                subtype_xmlid='mail.mt_note'
            )
            return False

    def _render_completed_survey_body(self, survey_name, survey_answers_html, survey_print_url, year, company):
        """Build HTML body for completed survey email (no template dependency on ctx)."""
        company_name = (company and company.name) or self.env.company.name or 'Company'
        logo_block = ''
        if company and company.logo:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            logo_url = url_join(base_url, f'/web/image/res.company/{company.id}/logo')
            logo_block = f'<img src="{html.escape(logo_url)}" alt="Logo" style="max-height: 50px; max-width: 200px;"/>'
        body = f'''
        <div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="background-color: #f4f4f4; padding: 20px; text-align: center; margin-bottom: 20px;">{logo_block}</div>
            <div style="padding: 0 20px;">
                <h2 style="color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px;">Dear {html.escape(self.name or '')},</h2>
                <p>Please find below the completed survey results for your reference.</p>
                <div style="background-color: #f9f9f9; border-left: 4px solid #3498db; padding: 10px; margin: 15px 0;">
                    <strong>Survey: {html.escape(survey_name)}</strong>
                </div>
                <div style="margin: 20px 0;">
                    <strong>Answers:</strong>
                    <div style="margin-top: 10px;">{survey_answers_html}</div>
                </div>
                <p style="text-align: center; margin: 25px 0;">
                    <a href="{html.escape(survey_print_url)}" style="display: inline-block; background-color: #3498db; color: white; padding: 12px 25px; text-decoration: none; border-radius: 5px; font-weight: bold;">View Full Survey</a>
                </p>
                <p style="margin-top: 20px; padding-top: 15px; border-top: 1px solid #ecf0f1;">
                    Best regards,<br/><strong>{html.escape(company_name)} Team</strong>
                </p>
            </div>
            <div style="background-color: #f4f4f4; color: #7f8c8d; text-align: center; padding: 10px; font-size: 0.8em; margin-top: 20px;">
                © {year} {html.escape(company_name)}. All rights reserved.
            </div>
        </div>
        '''
        return body.strip()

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
