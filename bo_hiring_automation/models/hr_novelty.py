# -*- coding: utf-8 -*-

import logging
import re

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .hiring_common import check_hiring_user, ensure_object

_logger = logging.getLogger(__name__)

_FILLER_TOKEN = re.compile(
    r'(?i)x{3,}|asdf+|qwerty|lorem|ipsum',
)
_FILLER_WHOLE = re.compile(
    r'(?i)^(x+|n/?a|asdf+|qwer\w*|test|prueba|xxx+|lorem|ipsum|none|null|s/?d|\.+|-+|_+)$',
)


class HrNovelty(models.Model):
    _inherit = 'hr.novelty'

    bo_hiring_profile_ready = fields.Boolean(
        string='Profile Ready',
        readonly=True,
        copy=False,
    )
    bo_hiring_profile_notes = fields.Text(
        string='Profile Check',
        readonly=True,
        copy=False,
    )
    bo_hiring_wage_min = fields.Float(
        string='Minimum wage',
        copy=False,
        help='Lower end of the salary range. The assigned wage is the maximum.',
    )
    bo_hiring_wage_negotiable = fields.Boolean(
        string='Salary to be agreed',
        copy=False,
        help='When enabled, minimum and maximum wages are not required.',
    )
    bo_hiring_project_type_id = fields.Many2one(
        'bo.hiring.project.type',
        string='Project type',
        ondelete='restrict',
        index=True,
        copy=False,
        help='Catalog project type for the hiring request.',
    )
    bo_hiring_applicant_ids = fields.One2many(
        related='hr_job_id.application_ids',
        string='Applicants',
        readonly=True,
    )
    bo_hiring_applicant_count = fields.Integer(
        string='Applications',
        compute='_compute_bo_hiring_applicant_count',
    )

    @api.depends('hr_job_id', 'hr_job_id.application_ids')
    def _compute_bo_hiring_applicant_count(self):
        for novelty in self:
            novelty.bo_hiring_applicant_count = len(novelty.bo_hiring_applicant_ids)

    @api.onchange('bo_hiring_wage_negotiable')
    def _onchange_bo_hiring_wage_negotiable(self):
        if self.bo_hiring_wage_negotiable:
            self.bo_hiring_wage_min = 0.0
            self.wage_assign = 0.0

    @api.onchange('bo_hiring_project_type_id')
    def _onchange_bo_hiring_project_type_id(self):
        self.project_type = self.bo_hiring_project_type_id.name or False

    def write(self, vals):
        if 'bo_hiring_project_type_id' in vals and 'project_type' not in vals:
            type_id = vals.get('bo_hiring_project_type_id')
            if type_id:
                project_type = self.env['bo.hiring.project.type'].browse(type_id)
                vals = dict(vals, project_type=project_type.name or False)
            else:
                vals = dict(vals, project_type=False)
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        Type = self.env['bo.hiring.project.type']
        for vals in vals_list:
            if vals.get('bo_hiring_project_type_id') and not vals.get('project_type'):
                project_type = Type.browse(vals['bo_hiring_project_type_id'])
                vals['project_type'] = project_type.name or False
        return super().create(vals_list)

    @api.constrains('bo_hiring_wage_min', 'wage_assign', 'bo_hiring_wage_negotiable')
    def _check_bo_hiring_wage_range(self):
        for novelty in self:
            if novelty.bo_hiring_wage_negotiable:
                continue
            if novelty.bo_hiring_wage_min < 0:
                raise ValidationError(_('The minimum wage cannot be negative.'))
            if (
                novelty.bo_hiring_wage_min
                and novelty.wage_assign
                and novelty.bo_hiring_wage_min > novelty.wage_assign
            ):
                raise ValidationError(_(
                    'The minimum wage cannot be greater than the maximum wage.'
                ))

    def _bo_hiring_profile_payload(self):
        self.ensure_one()
        payload = {
            'name': self.display_name,
            'job': self.hr_job_id.display_name if self.hr_job_id else '',
            'experience': self.experience_id.display_name if self.experience_id else '',
            'hiring_type': self.hiring_type or '',
            'observation': self.observation_recruitment or '',
            'reason': self.recruitment_reason_id.display_name if self.recruitment_reason_id else '',
            'project_type': (
                self.bo_hiring_project_type_id.display_name
                or self.project_type
                or ''
            ),
            'currency': self.currency_id.name or '',
            'wage_negotiable': bool(self.bo_hiring_wage_negotiable),
            'wage_min': 0.0 if self.bo_hiring_wage_negotiable else (self.bo_hiring_wage_min or 0.0),
            'wage': 0.0 if self.bo_hiring_wage_negotiable else (self.wage_assign or 0.0),
            'fixed_wage': self.Fix_wage_assing or 0.0,
            'bill': self.bill_id.display_name if self.bill_id else '',
            'knowledge': self.specific_knowledge or '',
            'start_of_work': fields.Datetime.to_string(self.start_of_work) if self.start_of_work else '',
            'functions': self.functions_job or '',
            'requires_knowledge_tests': bool(self.requires_knowledge_tests),
        }
        if 'studies_ids' in self._fields:
            payload['studies'] = self.studies_ids.mapped('display_name')
        return payload

    @api.model
    def _bo_hiring_text_issue(self, text, min_letters):
        """Return a short reason when free text is filler, or False."""
        raw = (text or '').strip()
        compact = re.sub(r'\s+', '', raw)
        if not compact:
            return 'empty'
        if _FILLER_WHOLE.match(compact) or _FILLER_TOKEN.search(raw):
            return 'placeholder'
        if re.fullmatch(r'(.)\1{2,}', compact):
            return 'placeholder'
        letters = re.findall(r'[A-Za-zÁÉÍÓÚÜáéíóúüÑñ]', raw)
        if not letters or len(letters) / len(compact) < 0.45:
            return 'symbols'
        if len(letters) < min_letters:
            return 'incoherent'
        words = re.findall(r'[A-Za-zÁÉÍÓÚÜáéíóúüÑñ]{2,}', raw)
        if min_letters >= 12 and len(words) < 3:
            return 'incoherent'
        return False

    def _bo_hiring_filler_findings(self):
        """Block profiles filled with placeholders or text that is not a job."""
        self.ensure_one()
        checks = (
            ('job', self.hr_job_id.name if self.hr_job_id else '', 2),
            ('functions', self.functions_job or '', 12),
            ('knowledge', self.specific_knowledge or '', 8),
            ('observation', self.observation_recruitment or '', 8),
        )
        findings = []
        for key, text, minimum in checks:
            issue = self._bo_hiring_text_issue(text, minimum)
            if issue:
                findings.append((key, issue))
        return findings

    def action_bo_hiring_check_profile(self):
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        service = self.env['bo.ai.service']
        for novelty in self:
            if not novelty.is_recruitment:
                raise UserError(_('Profile check applies only to recruitment novelties.'))
            result = ensure_object(service.generate_json(
                'bo_hiring.profile_check',
                context_data=novelty._bo_hiring_profile_payload(),
                call_type='profile_check',
                res_model=novelty._name,
                res_id=novelty.id,
            ))
            missing = result.get('missing') or []
            if not isinstance(missing, list):
                missing = [missing]
            findings = novelty._bo_hiring_filler_findings()
            for key, _issue in findings:
                if key not in missing:
                    missing.append(key)
            notes = (result.get('notes') or '').strip()
            if novelty.bo_hiring_wage_negotiable:
                wage_keys = {
                    'wage', 'wage_min', 'wage_max', 'fixed_wage', 'salary',
                    'salario', 'sueldo',
                }
                missing = [
                    item for item in missing
                    if str(item).strip().lower() not in wage_keys
                ]
                if notes:
                    notes = '\n'.join(
                        line for line in notes.splitlines()
                        if 'wage' not in line.lower()
                        and 'salario' not in line.lower()
                        and 'sueldo' not in line.lower()
                    ).strip()
            if findings:
                filler_line = _(
                    'The request has placeholder or incoherent text in: %s'
                ) % ', '.join(key for key, _issue in findings)
                notes = '%s\n%s' % (notes, filler_line) if notes else filler_line
            if missing:
                missing_line = _('Missing: %s') % ', '.join(str(item) for item in missing)
                notes = '%s\n%s' % (notes, missing_line) if notes else missing_line
            # After stripping wage gaps for "to be agreed", empty missing means ready.
            ready = not missing and not findings
            novelty.write({
                'bo_hiring_profile_ready': ready,
                'bo_hiring_profile_notes': notes or _('Profile reviewed.'),
            })
            novelty.message_post(
                body=_('Profile check: %(ready)s. %(notes)s') % {
                    'ready': _('ready') if novelty.bo_hiring_profile_ready else _('incomplete'),
                    'notes': novelty.bo_hiring_profile_notes or '',
                },
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_bo_hiring_review_incoming(self):
        """Review a portal hiring request and approve it when the profile is sound."""
        for novelty in self:
            try:
                novelty.with_context(bo_hiring_portal_review=True).action_approve()
            except (UserError, ValueError) as error:
                if novelty.bo_hiring_profile_ready:
                    approval_error = _('The hiring request could not be approved: %s') % error
                    notes = novelty.bo_hiring_profile_notes or ''
                    novelty._bo_hiring_notify_requester(
                        '%s\n%s' % (notes, approval_error) if notes else approval_error,
                        [],
                    )
            except Exception:
                _logger.exception(
                    'Hiring profile review failed for novelty %s', novelty.id,
                )
                novelty.message_post(
                    body=_('The hiring request could not be reviewed automatically. It stays in draft.'),
                    subtype_xmlid='mail.mt_note',
                )
        return True

    def action_approve(self, boss_employee=False):
        if self.env.context.get('bo_hiring_profile_checked'):
            return super().action_approve(boss_employee=boss_employee)
        pending_states = ('draft', 'wait', 'wait_comments')
        blocked = self.browse()
        for novelty in self.filtered(
            lambda item: item.is_recruitment and item.state in pending_states
        ):
            novelty.with_context(bo_hiring_skip_group_check=True).action_bo_hiring_check_profile()
            if novelty.bo_hiring_profile_ready:
                continue
            novelty._bo_hiring_notify_requester(novelty.bo_hiring_profile_notes, [])
            blocked |= novelty
        remaining = self - blocked
        result = True
        for novelty in remaining:
            if (
                novelty.is_recruitment
                and novelty.state in pending_states
                and novelty.event_id.is_aplica_fecha_final
                and not novelty.end_date
                and not novelty.is_horas_fijas
            ):
                novelty.end_date = novelty.start_of_work or novelty.start_date
            result = super(
                HrNovelty, novelty.with_context(bo_hiring_profile_checked=True),
            ).action_approve(boss_employee=boss_employee)
            if novelty.is_recruitment and self.env.context.get('bo_hiring_portal_review'):
                if novelty.state == 'approved':
                    body = _('The hiring profile is complete. The request was approved automatically.')
                elif novelty.state == 'wait_second_approval':
                    body = _('The hiring profile is complete and is waiting for the second approval.')
                else:
                    body = False
                if body:
                    novelty.message_post(body=body, subtype_xmlid='mail.mt_note')
        remaining.filtered(lambda item: item.state == 'approved')._bo_hiring_publish_recruitment()
        if blocked and not self.env.context.get('bo_hiring_portal_review'):
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Hiring request'),
                    'message': _(
                        'The hiring request needs changes. The requester was notified by email.'
                    ),
                    'type': 'warning',
                    'sticky': True,
                    'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                },
            }
        return result

    def action_second_approval(self):
        res = super().action_second_approval()
        self.filtered(lambda item: item.state == 'approved')._bo_hiring_publish_recruitment()
        return res

    def _bo_hiring_job_has_open_recruitment(self, job):
        """True when another open recruitment process already uses this job."""
        self.ensure_one()
        return bool(self.env['hr.novelty'].sudo().search_count([
            ('id', '!=', self.id),
            ('is_recruitment', '=', True),
            ('hr_job_id', '=', job.id),
            ('state', 'in', ('approved', 'wait_second_approval', 'processed')),
        ]))

    def _bo_hiring_duplicate_job_for_process(self, job):
        """Clone the job with 'temp' so two convocatorias stay independent."""
        self.ensure_one()
        base_name = (job.name or '').strip() or _('Job')
        copy_name = base_name if base_name.lower().endswith(' temp') else '%s temp' % base_name
        # Keep profile/survey settings; never carry over applicants or their report.
        # no_of_recruitment starts at 0: hr.novelty.action_recruitment() does +1,
        # so the temp job ends with exactly one vacancy (not original + 1).
        values = {
            'name': copy_name,
            'no_of_recruitment': 0,
            'bo_hiring_report_html': False,
            'bo_hiring_publication': False,
            'bo_hiring_linkedin_text': False,
            # Explicit: Binary attachments may not follow copy() without defaults.
            'bo_hiring_profile_pdf': job.bo_hiring_profile_pdf,
            'bo_hiring_profile_filename': job.bo_hiring_profile_filename,
        }
        if 'website_published' in job._fields:
            values['website_published'] = False
        if 'is_published' in job._fields:
            values['is_published'] = False
        if 'website_description' in job._fields:
            values['website_description'] = False
        if 'application_ids' in job._fields:
            values['application_ids'] = [(5, 0, 0)]
        new_job = job.copy(values)
        # Belt-and-suspenders: drop any applicants or report copied by other modules.
        # Keep the profile sheet; clear publication drafts only.
        clear_vals = {
            'bo_hiring_report_html': False,
            'bo_hiring_publication': False,
            'bo_hiring_linkedin_text': False,
            'no_of_recruitment': 0,
        }
        if job.bo_hiring_profile_pdf and not new_job.bo_hiring_profile_pdf:
            clear_vals['bo_hiring_profile_pdf'] = job.bo_hiring_profile_pdf
            clear_vals['bo_hiring_profile_filename'] = job.bo_hiring_profile_filename
        if 'website_description' in new_job._fields:
            clear_vals['website_description'] = False
        new_job.write(clear_vals)
        if 'application_ids' in new_job._fields and new_job.application_ids:
            # Duplicates created by copy() are new records; remove them from this job.
            new_job.application_ids.unlink()
        self.hr_job_id = new_job.id
        self.message_post(
            body=_(
                'Another recruitment process already used %(origin)s. '
                'A temporary job %(copy)s was created for this request.'
            ) % {
                'origin': job.display_name,
                'copy': new_job.display_name,
            },
            subtype_xmlid='mail.mt_note',
        )
        return new_job

    def _bo_hiring_publish_recruitment(self):
        """Open and publish the job once the recruitment novelty is approved."""
        for novelty in self:
            if not novelty.is_recruitment or novelty.state != 'approved' or not novelty.hr_job_id:
                continue
            if novelty.hr_novelty_job_id:
                continue
            job = novelty.hr_job_id
            if novelty._bo_hiring_job_has_open_recruitment(job):
                job = novelty._bo_hiring_duplicate_job_for_process(job)
            if 'state' in job._fields and job.state != 'recruit' and hasattr(job, 'set_recruit'):
                job.set_recruit()
            publish_values = {}
            if 'website_published' in job._fields and not job.website_published:
                publish_values['website_published'] = True
            if 'is_published' in job._fields and not job.is_published:
                publish_values['is_published'] = True
            if publish_values:
                job.write(publish_values)
            try:
                job.with_context(bo_hiring_skip_group_check=True).action_bo_hiring_generate_publication()
            except Exception:
                _logger.exception(
                    'Could not draft publication for job %s from novelty %s',
                    job.id, novelty.id,
                )
            novelty.action_recruitment()
            novelty.message_post(
                body=_('The job position was published for recruitment.'),
                subtype_xmlid='mail.mt_note',
            )

    def _bo_hiring_notify_created(self):
        """Email the requester when a hiring request is created."""
        for novelty in self.filtered('is_recruitment'):
            template = novelty._bo_hiring_mail_template(
                'bo_hiring_automation.novelty_created_mail_template_id',
                'bo_hiring_automation.mail_template_novelty_created',
            )
            partner = novelty._bo_hiring_requester_partner()
            if not template:
                continue
            if partner:
                novelty.message_subscribe(partner_ids=partner.ids)
            body = template._render_field('body_html', novelty.ids).get(novelty.id) or ''
            subject = template._render_field('subject', novelty.ids).get(novelty.id) or ''
            post_values = {
                'body': Markup(body),
                'subject': subject or _('Hiring request %s') % (novelty.name or ''),
                'message_type': 'comment',
                'subtype_xmlid': 'mail.mt_comment',
                'partner_ids': partner.ids if partner else [],
                'mail_auto_delete': False,
            }
            if novelty.company_id.email_formatted:
                post_values['email_from'] = novelty.company_id.email_formatted
            novelty.message_post(**post_values)
            email_to = False
            if partner and partner.email:
                email_to = partner.email
            elif novelty.employee_id.work_email:
                email_to = novelty.employee_id.work_email
            if email_to:
                template.send_mail(
                    novelty.id,
                    force_send=True,
                    email_values={
                        'email_to': email_to,
                        'recipient_ids': [],
                        'auto_delete': False,
                    },
                )
        return True

    def _bo_hiring_requester_partner(self):
        self.ensure_one()
        employee = self.employee_id
        partner = employee.user_id.partner_id
        if not partner and 'work_contact_id' in employee._fields:
            partner = employee.work_contact_id
        return partner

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

    def _bo_hiring_notify_requester(self, notes, missing):
        """Email the requester from the novelty chatter when it cannot be generated."""
        self.ensure_one()
        lines = [notes or _('The profile is incomplete.')]
        if missing:
            lines.append(_('Missing: %s') % ', '.join(str(item) for item in missing))
        observation = '\n'.join(lines)
        if observation != (self.bo_hiring_profile_notes or ''):
            self.bo_hiring_profile_notes = observation
        template = self._bo_hiring_mail_template(
            'bo_hiring_automation.novelty_blocked_mail_template_id',
            'bo_hiring_automation.mail_template_novelty_not_generated',
        )
        partner = self._bo_hiring_requester_partner()
        if template:
            body = template._render_field('body_html', self.ids).get(self.id) or ''
            subject = template._render_field('subject', self.ids).get(self.id) or ''
        else:
            body = '<p>%s</p><p style="white-space: pre-line;">%s</p>' % (
                _('The hiring request could not be generated.'),
                observation,
            )
            subject = _('Hiring request %s') % (self.name or '')
        if partner:
            self.message_subscribe(partner_ids=partner.ids)
        post_values = {
            'body': Markup(body),
            'subject': subject or _('Hiring request %s') % (self.name or ''),
            'message_type': 'comment',
            'subtype_xmlid': 'mail.mt_comment',
            'partner_ids': partner.ids if partner else [],
            'mail_auto_delete': False,
        }
        if self.company_id.email_formatted:
            post_values['email_from'] = self.company_id.email_formatted
        self.message_post(**post_values)
