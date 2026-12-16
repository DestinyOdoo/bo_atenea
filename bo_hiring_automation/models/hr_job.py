# -*- coding: utf-8 -*-

import logging
import re

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .hiring_common import as_record_id, check_hiring_user, GROUP_MANAGER, ensure_object

_logger = logging.getLogger(__name__)

PROCURADURIA_URL = 'https://www.procuraduria.gov.co/pages/certificado-antecedentes.aspx'

# AI drafts may already mention salary; avoid appending a second block.
_SALARY_ALREADY_RE = re.compile(
    r'(?is)(?:salario|sueldo|salary|wage|a\s+convenir|to\s+be\s+agreed|'
    r'rango\s+salarial|salary\s+range)',
)


class HrJob(models.Model):
    _inherit = 'hr.job'

    bo_hiring_profile_pdf = fields.Binary(
        string='Profile Sheet',
        attachment=True,
    )
    bo_hiring_profile_filename = fields.Char(
        string='Profile Sheet Filename',
    )
    bo_hiring_survey_id = fields.Many2one(
        'survey.survey',
        string='Mandatory Survey',
        help='The offer cannot be prepared until the applicant completes this survey.',
    )
    bo_hiring_publication = fields.Html(
        string='Publication Draft',
        sanitize=True,
        copy=False,
    )
    bo_hiring_linkedin_text = fields.Text(
        string='LinkedIn Text',
        copy=False,
    )
    bo_hiring_report_html = fields.Html(
        string='Informe de candidatos',
        sanitize=True,
        readonly=True,
        copy=False,
    )
    bo_hiring_novelty_ids = fields.One2many(
        'hr.novelty',
        'hr_job_id',
        string='Hiring Requests',
        domain=[('is_recruitment', '=', True)],
    )
    bo_hiring_novelty_count = fields.Integer(
        string='Hiring Request Count',
        compute='_compute_bo_hiring_novelty_count',
    )

    def _bo_hiring_recruitment_novelties(self):
        """All recruitment novelties linked to this job (not only the latest)."""
        self.ensure_one()
        return self.bo_hiring_novelty_ids.filtered('is_recruitment')

    def _bo_hiring_active_recruitment_novelties(self):
        """Approved recruitment novelties still open for interview/selection."""
        self.ensure_one()
        return self._bo_hiring_recruitment_novelties().filtered(
            lambda novelty: novelty.state == 'approved'
        )

    @api.depends('bo_hiring_novelty_ids', 'bo_hiring_novelty_ids.is_recruitment')
    def _compute_bo_hiring_novelty_count(self):
        for job in self:
            job.bo_hiring_novelty_count = len(job._bo_hiring_recruitment_novelties())

    def action_bo_hiring_open_novelty(self):
        self.ensure_one()
        novelties = self._bo_hiring_recruitment_novelties()
        if not novelties:
            raise UserError(_('This job has no hiring request.'))
        action = {
            'type': 'ir.actions.act_window',
            'name': _('Hiring Requests'),
            'res_model': 'hr.novelty',
            'domain': [('id', 'in', novelties.ids)],
            'view_mode': 'tree,form',
            'target': 'current',
            'context': {
                'default_hr_job_id': self.id,
            },
        }
        if len(novelties) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': novelties.id,
                'domain': [],
            })
        return action

    def _bo_hiring_close_after_contract_signed(self):
        """Unpublish the website offer and set the job back to Open (not recruiting)."""
        for job in self:
            publish_values = {}
            if 'website_published' in job._fields and job.website_published:
                publish_values['website_published'] = False
            if 'is_published' in job._fields and job.is_published:
                publish_values['is_published'] = False
            if publish_values:
                job.write(publish_values)
            if (
                'state' in job._fields
                and job.state == 'recruit'
                and hasattr(job, 'set_open')
            ):
                job.set_open()
            job.message_post(
                body=_(
                    'The job offer was unpublished and the position was set to Open '
                    'after the contract was signed.'
                ),
                subtype_xmlid='mail.mt_note',
            )
        return True

    @api.constrains('bo_hiring_profile_filename')
    def _check_bo_hiring_profile_pdf(self):
        for job in self:
            name = (job.bo_hiring_profile_filename or '').lower()
            if name and not name.endswith('.pdf'):
                raise ValidationError(_('The profile sheet must be a PDF file.'))

    def _bo_hiring_salary_from_novelty(self):
        """Salary data for the published job page (range or to be agreed)."""
        self.ensure_one()
        novelty = self._bo_hiring_active_recruitment_novelties()[:1]
        if not novelty:
            novelty = self._bo_hiring_recruitment_novelties().sorted('id', reverse=True)[:1]
        if not novelty:
            return {
                'wage_negotiable': False,
                'wage_min': 0.0,
                'wage': 0.0,
                'currency': '',
                'salary_label': '',
            }
        currency = novelty.currency_id.name or ''
        if novelty.bo_hiring_wage_negotiable:
            label = _('Salary to be agreed')
        elif novelty.bo_hiring_wage_min or novelty.wage_assign:
            label = _('Salary range: %(min)s - %(max)s %(currency)s') % {
                'min': novelty.bo_hiring_wage_min or 0.0,
                'max': novelty.wage_assign or 0.0,
                'currency': currency,
            }
        else:
            label = ''
        return {
            'wage_negotiable': bool(novelty.bo_hiring_wage_negotiable),
            'wage_min': novelty.bo_hiring_wage_min or 0.0,
            'wage': novelty.wage_assign or 0.0,
            'currency': currency,
            'salary_label': label,
        }

    def _bo_hiring_salary_publication_html(self):
        self.ensure_one()
        data = self._bo_hiring_salary_from_novelty()
        if not data.get('salary_label'):
            return ''
        return '<p><strong>%s</strong></p>' % data['salary_label']

    def _bo_hiring_text_has_salary(self, text):
        """True when the draft already mentions salary (any wording)."""
        return bool(text and _SALARY_ALREADY_RE.search(text))

    def _bo_hiring_profile_payload(self):
        self.ensure_one()
        skills = []
        if 'skill_ids' in self._fields:
            skills = self.skill_ids.mapped('display_name')
        salary = self._bo_hiring_salary_from_novelty()
        return {
            'name': self.name,
            'description': self.description or '',
            'requirements': self.requirements if 'requirements' in self._fields else '',
            'department': self.department_id.display_name if self.department_id else '',
            'company': self.company_id.display_name if self.company_id else '',
            'skills': skills,
            'no_of_recruitment': self.no_of_recruitment,
            'wage_negotiable': salary['wage_negotiable'],
            'wage_min': salary['wage_min'],
            'wage': salary['wage'],
            'currency': salary['currency'],
            'salary_label': salary['salary_label'],
        }

    def action_bo_hiring_generate_publication(self):
        check_hiring_user(self.env)
        self.ensure_one()
        result = ensure_object(self.env['bo.ai.service'].generate_json(
            'bo_hiring.job_publication',
            context_data=self._bo_hiring_profile_payload(),
            call_type='job_publication',
            res_model=self._name,
            res_id=self.id,
        ))
        # Salary is appended once by Odoo; skip if the AI draft already has it.
        website_html = result.get('website_html') or ''
        salary_html = self._bo_hiring_salary_publication_html()
        if (
            salary_html
            and salary_html not in website_html
            and not self._bo_hiring_text_has_salary(website_html)
        ):
            website_html = '%s%s' % (website_html, salary_html)
        linkedin = result.get('linkedin_text') or ''
        salary_label = self._bo_hiring_salary_from_novelty().get('salary_label') or ''
        if (
            salary_label
            and salary_label not in linkedin
            and not self._bo_hiring_text_has_salary(linkedin)
        ):
            linkedin = '%s\n%s' % (linkedin, salary_label) if linkedin else salary_label
        self.write({
            'bo_hiring_publication': website_html,
            'bo_hiring_linkedin_text': linkedin,
        })
        if 'website_description' in self._fields and website_html:
            self.website_description = website_html
        self.message_post(
            body=_('AI drafted the job publication. Review it before sharing.'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def action_bo_hiring_share_linkedin(self):
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_(
                'Only a Hiring Automation administrator can share the job on LinkedIn.'
            ))
        self.ensure_one()
        params = self.env['ir.config_parameter'].sudo()
        token = (params.get_param('bo_hiring_automation.linkedin_access_token') or '').strip()
        author = (params.get_param('bo_hiring_automation.linkedin_author_urn') or '').strip()
        if not token or not author:
            raise UserError(_(
                'Set the LinkedIn access token and author URN in Hiring Automation settings.'
            ))
        text = (self.bo_hiring_linkedin_text or self.name or '').strip()
        if not text:
            raise UserError(_('Generate the publication draft before sharing on LinkedIn.'))
        payload = {
            'author': author,
            'lifecycleState': 'PUBLISHED',
            'specificContent': {
                'com.linkedin.ugc.ShareContent': {
                    'shareCommentary': {'text': text[:3000]},
                    'shareMediaCategory': 'NONE',
                },
            },
            'visibility': {
                'com.linkedin.ugc.MemberNetworkVisibility': 'PUBLIC',
            },
        }
        try:
            response = requests.post(
                'https://api.linkedin.com/v2/ugcPosts',
                json=payload,
                headers={
                    'Authorization': 'Bearer %s' % token,
                    'X-Restli-Protocol-Version': '2.0.0',
                    'Content-Type': 'application/json',
                },
                timeout=30,
            )
        except requests.RequestException as exc:
            _logger.exception('LinkedIn share failed for job %s', self.id)
            raise UserError(_('LinkedIn did not accept the post: %s') % exc) from exc
        if response.status_code not in (200, 201):
            raise UserError(_(
                'LinkedIn returned %(status)s: %(body)s'
            ) % {'status': response.status_code, 'body': (response.text or '')[:500]})
        self.message_post(
            body=_('Job shared on LinkedIn.'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def action_bo_hiring_rank_applicants(self):
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        applicants = self.env['hr.applicant'].search([
            ('job_id', 'in', self.ids),
            ('active', '=', True),
        ])
        if not applicants:
            raise UserError(_('This job has no active applicants to rank.'))
        applicants.with_context(bo_hiring_from_job_rank=True).action_bo_hiring_rank()
        for job in self:
            job._bo_hiring_write_comparison_report()
        return True

    def _bo_hiring_format_comparison_report_html(self, applicants, ai_html=''):
        """Build an organized candidate report: one dashed line per applicant.

        Uses ranking score/recommendation/reason so feedback stays readable even
        when the AI returns a dense paragraph.
        """
        recommendation_labels = dict(
            self.env['hr.applicant']._fields['bo_hiring_recommendation']._description_selection(
                self.env,
            )
        )
        blocks = ['<p><strong>%s</strong></p>' % _('Informe de candidatos')]
        for applicant in applicants:
            name = applicant.partner_name or applicant.display_name or _('Applicant')
            score = applicant.bo_hiring_score or 0.0
            recommendation = applicant.bo_hiring_recommendation or 'pending'
            rec_label = recommendation_labels.get(recommendation, recommendation)
            reason = (applicant.bo_hiring_rank_reason or '').strip()
            reason = re.sub(r'\s+', ' ', reason)
            line = '- <strong>%s</strong> (%.0f) — %s' % (name, score, rec_label)
            if reason:
                line = '%s: %s' % (line, reason)
            blocks.append('<p>%s</p>' % line)
        ai_text = (ai_html or '').strip()
        if ai_text:
            # Keep a short AI summary below the structured list when present.
            plain = re.sub(r'<[^>]+>', ' ', ai_text)
            plain = re.sub(r'\s+', ' ', plain).strip()
            if plain:
                blocks.append(
                    '<p><strong>%s</strong></p><p>%s</p>' % (
                        _('Resumen IA'),
                        plain,
                    )
                )
        return '\n'.join(blocks)

    def _bo_hiring_write_comparison_report(self):
        self.ensure_one()
        applicants = self.env['hr.applicant'].search([
            ('job_id', '=', self.id),
            ('active', '=', True),
            ('bo_hiring_score', '>', 0),
        ], order='bo_hiring_score desc, id', limit=10)
        if not applicants:
            return
        payload = [{
            'id': applicant.id,
            'name': applicant.partner_name or applicant.display_name,
            'score': applicant.bo_hiring_score,
            'recommendation': applicant.bo_hiring_recommendation,
            'reason': applicant.bo_hiring_rank_reason or '',
        } for applicant in applicants]
        result = ensure_object(self.env['bo.ai.service'].generate_json(
            'bo_hiring.candidate_report',
            context_data={
                'job': self._bo_hiring_profile_payload(),
                'applicants': payload,
            },
            call_type='candidate_report',
            res_model=self._name,
            res_id=self.id,
        ))
        ai_html = result.get('report_html') or ''
        html = self._bo_hiring_format_comparison_report_html(applicants, ai_html)
        self.bo_hiring_report_html = html
        if html:
            self.message_post(body=html, subtype_xmlid='mail.mt_note')
        selected_id = as_record_id(result.get('selected_applicant_id'))
        backup_id = as_record_id(result.get('backup_applicant_id'))
        if backup_id == selected_id:
            backup_id = 0
        self._bo_hiring_mark_applicant(selected_id, 'selected')
        self._bo_hiring_mark_applicant(backup_id, 'backup')

    def _bo_hiring_mark_applicant(self, raw_id, recommendation):
        applicant = self.env['hr.applicant'].browse(as_record_id(raw_id)).exists()
        if applicant.job_id == self:
            applicant.bo_hiring_recommendation = recommendation
            if recommendation == 'selected':
                applicant._bo_hiring_move_to_selection()
