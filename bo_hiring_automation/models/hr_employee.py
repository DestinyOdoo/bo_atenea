# -*- coding: utf-8 -*-

from markupsafe import Markup, escape

from odoo import _, fields, models
from odoo.exceptions import UserError

from .hiring_common import GROUP_MANAGER


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    bo_hiring_onboarding_html = fields.Html(
        string='Onboarding Pack',
        sanitize=True,
        copy=False,
    )

    def _bo_hiring_mail_template(self, param_key, xmlid):
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param(param_key)
        try:
            template_id = int(template_id) if template_id else 0
        except (TypeError, ValueError):
            template_id = 0
        template = self.env['mail.template'].browse(template_id).exists()
        if template and template.model != self._name:
            template = self.env['mail.template']
        if not template:
            template = self.env.ref(xmlid, raise_if_not_found=False)
        return template

    def _bo_hiring_post_mail(self, template, partners, attachment_ids=None):
        """Send a template from the employee chatter and keep the email."""
        self.ensure_one()
        body = template._render_field('body_html', self.ids)[self.id]
        subject = template._render_field('subject', self.ids)[self.id]
        company = self.company_id or self.env.company
        post_values = {
            'body': Markup(body or ''),
            'subject': subject or _('Onboarding pack'),
            'message_type': 'comment',
            'subtype_xmlid': 'mail.mt_comment',
            'partner_ids': partners.ids,
            'mail_auto_delete': False,
        }
        if attachment_ids:
            post_values['attachment_ids'] = attachment_ids
        if company.email_formatted:
            post_values['email_from'] = company.email_formatted
        self.message_post(**post_values)

    def action_bo_hiring_send_onboarding(self):
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_('Only a Hiring Automation administrator can send the onboarding pack.'))
        Document = self.env['bo.hiring.onboarding.document']
        for employee in self:
            company = employee.company_id or self.env.company
            documents = Document._documents_for_company(company)
            if not documents:
                raise UserError(_('Configure at least one onboarding document.'))
            partner = self.env['res.partner']
            if 'work_contact_id' in employee._fields and employee.work_contact_id:
                partner = employee.work_contact_id
            elif employee.user_id:
                partner = employee.user_id.partner_id
            if not partner:
                raise UserError(_(
                    'Employee "%s" has no work contact to receive the onboarding pack.'
                ) % employee.display_name)
            employee.bo_hiring_onboarding_html = Markup('<ul>%s</ul>') % Markup('').join(
                Markup('<li><b>%s</b> %s</li>') % (
                    escape(document.name or ''),
                    escape(document.url or ''),
                )
                for document in documents
            )
            template = employee._bo_hiring_mail_template(
                'bo_hiring_automation.employee_onboarding_mail_template_id',
                'bo_hiring_automation.mail_template_employee_onboarding',
            )
            if not template:
                raise UserError(_('Configure the employee onboarding template.'))
            employee._bo_hiring_post_mail(
                template,
                partner,
                attachment_ids=documents._bo_hiring_attachment_copies().ids,
            )
        return True
