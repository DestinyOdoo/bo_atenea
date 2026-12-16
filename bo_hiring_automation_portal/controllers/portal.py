# -*- coding: utf-8 -*-

import base64
import logging
from datetime import datetime
from urllib.parse import quote

import pytz

from odoo import fields, http, _
from odoo.exceptions import AccessError, UserError, ValidationError
from werkzeug.exceptions import NotFound
from odoo.http import request
from odoo.tools import html2plaintext
from odoo.addons.portal.controllers.portal import CustomerPortal

_logger = logging.getLogger(__name__)

GROUP_HIRING_PORTAL = 'bo_hiring_automation_portal.group_bo_hiring_portal'


class PortalHiringRequest(CustomerPortal):
    _EDITABLE_STATES = ('draft', 'wait', 'wait_comments', 'wait_second_approval')

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'hiring_request_count' in counters:
            if not self._hiring_has_portal_group() or not self._hiring_events():
                values['hiring_request_count'] = 0
            else:
                values['hiring_request_count'] = self._hiring_request_domain_count()
        return values

    def _hiring_has_portal_group(self):
        return request.env.user.has_group(GROUP_HIRING_PORTAL)

    def _hiring_employee(self):
        """Optional employee linked to the portal user (not required)."""
        return request.env['hr.employee'].sudo().search([
            ('user_id', '=', request.env.user.id),
        ], limit=1)

    def _hiring_company(self, employee=False):
        if employee and employee.company_id:
            return employee.company_id
        return request.env.user.company_id or request.env.company

    def _hiring_events(self):
        return request.env['hr.novelty.event'].sudo().search([
            ('is_recruitment', '=', True),
            ('active', '=', True),
            ('portal_allowed_user_ids', 'in', request.env.user.id),
        ])

    def _hiring_novelty_env(self):
        # sudo after _require_hiring_access: portal users need to read related
        # catalogs (hr.job, experience, etc.) that multi-company rules block.
        return request.env['hr.novelty'].sudo().with_context(bo_hiring_portal=True)

    def _hiring_request_domain_count(self, employee=False):
        return self._hiring_novelty_env().search_count(self._hiring_request_domain())

    def _hiring_request_domain(self, employee=False):
        user = request.env.user
        return [
            ('event_id.is_recruitment', '=', True),
            ('event_id.portal_allowed_user_ids', 'in', user.id),
            '|',
            ('create_uid', '=', user.id),
            ('employee_id.user_id', '=', user.id),
        ]

    def _require_hiring_access(self):
        if not self._hiring_has_portal_group():
            raise AccessError(_('You are not allowed to request a new hire.'))
        events = self._hiring_events()
        if not events:
            raise AccessError(_('You are not allowed to request a new hire.'))
        return self._hiring_employee(), events

    def _option_records(self, employee):
        company = self._hiring_company(employee)
        job_domain = [('active', '=', True)]
        if company:
            job_domain = ['|', ('company_id', '=', False), ('company_id', '=', company.id)] + job_domain
        Job = request.env['hr.job'].sudo()
        Experience = request.env['hr.experience.time'].sudo()
        Reason = request.env['recruitment.reason'].sudo()
        Partner = request.env['res.partner'].sudo()
        partner_domain = [('is_company', '=', True)]
        if company:
            partner_domain = [
                '&', ('is_company', '=', True),
                '|', ('company_id', '=', False), ('company_id', '=', company.id),
            ]
        ProjectType = request.env['bo.hiring.project.type'].sudo()
        return {
            'jobs': Job.search(job_domain, order='name'),
            'experiences': Experience.search([('active', '=', True)], order='name'),
            'reasons': Reason.search([], order='name'),
            'project_types': ProjectType.search([('active', '=', True)], order='sequence, name'),
            'partners': Partner.search(partner_domain, order='name', limit=300),
            'currencies': request.env['res.currency'].sudo().search(
                [('active', '=', True)], order='name',
            ),
        }

    def _selected_currency(self, employee, currencies, post):
        selected = currencies.filtered(
            lambda item: str(item.id) == (post.get('currency_id') or '')
        )[:1]
        if selected:
            return selected
        company_currency = self._hiring_company(employee).currency_id
        if company_currency and company_currency in currencies:
            return company_currency
        cop = currencies.filtered(lambda item: item.name == 'COP')[:1]
        return cop or currencies[:1]

    def _form_values(self, employee, events, error=None, post=None):
        values = self._prepare_portal_layout_values()
        options = self._option_records(employee)
        values.update(options)
        values.update({
            'employee': employee,
            'events': events,
            'selected_currency': self._selected_currency(
                employee, options['currencies'], post or {},
            ),
            'page_name': 'hiring_request',
            'error': error,
            'post': post or {},
        })
        return values

    def _parse_float(self, value):
        text = (value or '').strip().replace('$', '').replace('COP', '').replace(' ', '')
        if not text:
            return 0.0
        if ',' in text and '.' in text:
            if text.rfind(',') > text.rfind('.'):
                text = text.replace('.', '').replace(',', '.')
            else:
                text = text.replace(',', '')
        elif ',' in text:
            text = text.replace('.', '').replace(',', '.')
        elif text.count('.') > 1:
            text = text.replace('.', '')
        return float(text)

    def _parse_user_date(self, value):
        text = (value or '').strip()[:10]
        if not text:
            return False
        naive = datetime.strptime(text, '%Y-%m-%d')
        tz_name = request.env.user.tz or 'UTC'
        local = pytz.timezone(tz_name).localize(naive)
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    @http.route(['/my/hiring-requests'], type='http', auth='user', website=True, sitemap=False)
    def portal_my_hiring_requests(self, **kwargs):
        employee, events = self._require_hiring_access()
        requests = self._hiring_novelty_env().search(
            self._hiring_request_domain(),
            order='id desc',
        )
        values = self._prepare_portal_layout_values()
        values.update({
            'hiring_requests': requests,
            'page_name': 'hiring_request',
            'reference': kwargs.get('reference'),
            'message': kwargs.get('message'),
        })
        return request.render('bo_hiring_automation_portal.portal_my_hiring_requests', values)

    @http.route(
        ['/my/hiring-requests/jobs/<int:job_id>/profile'],
        type='http', auth='user', website=True, sitemap=False,
    )
    def portal_hiring_job_profile(self, job_id, **kwargs):
        employee, _events = self._require_hiring_access()
        job = self._option_records(employee)['jobs'].filtered(lambda item: item.id == job_id)[:1]
        filename = (job.bo_hiring_profile_filename or '') if job else ''
        if not job or not filename.lower().endswith('.pdf') or not job.bo_hiring_profile_pdf:
            raise NotFound()
        data = base64.b64decode(job.bo_hiring_profile_pdf)
        safe_name = filename.replace('"', '').replace('\n', '').replace('\r', '')
        return request.make_response(data, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', 'inline; filename="%s"' % safe_name),
            ('X-Content-Type-Options', 'nosniff'),
        ])

    @http.route(['/my/hiring-requests/new'], type='http', auth='user', website=True, sitemap=False)
    def portal_hiring_request_new(self, **kwargs):
        employee, events = self._require_hiring_access()
        return request.render(
            'bo_hiring_automation_portal.portal_hiring_request_new',
            self._form_values(employee, events),
        )

    @http.route(
        ['/my/hiring-requests/create'],
        type='http', auth='user', website=True, methods=['POST'], csrf=True, sitemap=False,
    )
    def portal_hiring_request_create(self, **post):
        employee, events = self._require_hiring_access()
        try:
            novelty = self._create_hiring_request(employee, events, post)
        except (AccessError, UserError, ValidationError, ValueError) as error:
            return request.render(
                'bo_hiring_automation_portal.portal_hiring_request_new',
                self._form_values(employee, events, error=str(error), post=post),
            )
        return request.redirect(
            '/my/hiring-requests?message=created&reference=%s' % quote(novelty.name or '')
        )

    def _hiring_request_editable(self, novelty):
        return novelty.state in self._EDITABLE_STATES

    def _novelty_form_post(self, novelty):
        start = ''
        if novelty.start_of_work:
            local = fields.Datetime.context_timestamp(novelty, novelty.start_of_work)
            start = local.strftime('%Y-%m-%d')

        def amount(value):
            number = value or 0.0
            if not number:
                return ''
            if float(number).is_integer():
                return str(int(number))
            return str(number)

        return {
            'event_id': str(novelty.event_id.id or ''),
            'hr_job_id': str(novelty.hr_job_id.id or ''),
            'experience_id': str(novelty.experience_id.id or ''),
            'hiring_type': novelty.hiring_type or '',
            'recruitment_reason_id': str(novelty.recruitment_reason_id.id or ''),
            'bo_hiring_project_type_id': str(novelty.bo_hiring_project_type_id.id or ''),
            'currency_id': str(novelty.currency_id.id or ''),
            'start_of_work': start,
            'bo_hiring_wage_negotiable': '1' if novelty.bo_hiring_wage_negotiable else '',
            'bo_hiring_wage_min': amount(novelty.bo_hiring_wage_min),
            'wage_assign': amount(novelty.wage_assign),
            'bill_id': str(novelty.bill_id.id or ''),
            'observation_recruitment': novelty.observation_recruitment or '',
            'specific_knowledge': novelty.specific_knowledge or '',
            'functions_job': novelty.functions_job or '',
            'requires_knowledge_tests': '1' if novelty.requires_knowledge_tests else '',
        }

    def _hiring_request_values(self, employee, events, post):
        event = events.filtered(lambda item: str(item.id) == (post.get('event_id') or ''))[:1]
        if not event and len(events) == 1:
            event = events
        if not event:
            raise UserError(_('Select the recruitment event.'))
        if not event.type_id or not event.subtype_id:
            raise UserError(_('The recruitment event needs a type and a subtype.'))

        options = self._option_records(employee)
        job = options['jobs'].filtered(lambda item: str(item.id) == (post.get('hr_job_id') or ''))[:1]
        experience = options['experiences'].filtered(
            lambda item: str(item.id) == (post.get('experience_id') or '')
        )[:1]
        reason = options['reasons'].filtered(
            lambda item: str(item.id) == (post.get('recruitment_reason_id') or '')
        )[:1]
        project_type = options['project_types'].filtered(
            lambda item: str(item.id) == (post.get('bo_hiring_project_type_id') or '')
        )[:1]
        bill = options['partners'].filtered(
            lambda item: str(item.id) == (post.get('bill_id') or '')
        )[:1]
        hiring_type = post.get('hiring_type') or ''
        if hiring_type not in ('direct', 'temporary'):
            raise UserError(_('Select the hiring type.'))
        if not job:
            raise UserError(_('Select the job position.'))
        if not experience:
            raise UserError(_('Select the experience.'))
        if not reason:
            raise UserError(_('Select the recruitment reason.'))
        if not project_type:
            raise UserError(_('Select the project type.'))

        observation = (post.get('observation_recruitment') or '').strip()
        knowledge = (post.get('specific_knowledge') or '').strip()
        functions_job = (post.get('functions_job') or '').strip()
        if not observation:
            raise UserError(_('Write the recruitment observation.'))
        if not knowledge:
            raise UserError(_('Write the required knowledge.'))
        if not functions_job:
            raise UserError(_('Write the job functions.'))

        wage_negotiable = bool(post.get('bo_hiring_wage_negotiable'))
        try:
            wage_min = self._parse_float(post.get('bo_hiring_wage_min')) if not wage_negotiable else 0.0
            wage = self._parse_float(post.get('wage_assign')) if not wage_negotiable else 0.0
        except ValueError as error:
            raise UserError(_('Wage amounts must be numbers.')) from error
        if not wage_negotiable:
            if wage_min <= 0:
                raise UserError(_('The minimum wage must be greater than zero.'))
            if wage <= 0:
                raise UserError(_('The maximum wage must be greater than zero.'))
            if wage_min > wage:
                raise UserError(_('The minimum wage cannot be greater than the maximum wage.'))

        try:
            start_of_work = self._parse_user_date(post.get('start_of_work'))
        except ValueError as error:
            raise UserError(_('The start of work date is not valid.')) from error
        if not start_of_work:
            raise UserError(_('Set the start of work.'))

        currencies = options['currencies']
        currency = currencies.filtered(
            lambda item: str(item.id) == (post.get('currency_id') or '')
        )[:1]
        if not currency:
            raise UserError(_('Select the currency.'))

        company = self._hiring_company(employee)
        values = {
            'employee_id': employee.id if employee else False,
            'company_id': company.id,
            'type_id': event.type_id.id,
            'subtype_id': event.subtype_id.id,
            'event_id': event.id,
            'start_date': start_of_work,
            'description': _('Hiring request from the portal'),
            'hr_job_id': job.id,
            'experience_id': experience.id,
            'hiring_type': hiring_type,
            'observation_recruitment': observation,
            'recruitment_reason_id': reason.id,
            'bo_hiring_project_type_id': project_type.id,
            'currency_id': currency.id,
            'bo_hiring_wage_negotiable': wage_negotiable,
            'bo_hiring_wage_min': wage_min,
            'wage_assign': wage,
            'bill_id': bill.id if bill else False,
            'specific_knowledge': knowledge,
            'start_of_work': start_of_work,
            'functions_job': functions_job,
            'requires_knowledge_tests': bool(post.get('requires_knowledge_tests')),
        }
        return values

    def _create_hiring_request(self, employee, events, post):
        values = self._hiring_request_values(employee, events, post)
        novelty = self._hiring_novelty_env().create(values)
        if novelty:
            try:
                novelty.sudo()._bo_hiring_notify_created()
            except Exception:
                _logger.exception(
                    'Hiring created notification failed for novelty %s', novelty.id,
                )
            novelty.sudo().with_context(
                bo_hiring_portal=True,
            ).action_bo_hiring_review_incoming()
        return novelty

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>'],
        type='http', auth='user', website=True, sitemap=False,
    )
    def portal_hiring_request_detail(self, novelty_id, **kwargs):
        self._require_hiring_access()
        novelty = self._hiring_request_record(novelty_id)
        values = self._prepare_portal_layout_values()
        values.update({
            'hiring_request': novelty,
            'can_edit': self._hiring_request_editable(novelty),
            'message': kwargs.get('message'),
            'page_name': 'hiring_request',
        })
        return request.render('bo_hiring_automation_portal.portal_hiring_request_detail', values)

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>/edit'],
        type='http', auth='user', website=True, sitemap=False,
        methods=['GET', 'POST'], csrf=True,
    )
    def portal_hiring_request_edit(self, novelty_id, **post):
        employee, events = self._require_hiring_access()
        novelty = self._hiring_request_record(novelty_id)
        if not self._hiring_request_editable(novelty):
            return request.redirect('/my/hiring-requests/%s' % novelty.id)
        if request.httprequest.method == 'POST':
            try:
                values = self._hiring_request_values(employee, events, post)
                if novelty.state != 'draft':
                    values['state'] = 'draft'
                novelty.write(values)
                novelty.sudo().with_context(
                    bo_hiring_portal=True,
                ).action_bo_hiring_review_incoming()
            except (AccessError, UserError, ValidationError, ValueError) as error:
                form_values = self._form_values(employee, events, error=str(error), post=post)
                form_values['hiring_request'] = novelty
                return request.render(
                    'bo_hiring_automation_portal.portal_hiring_request_new',
                    form_values,
                )
            return request.redirect(
                '/my/hiring-requests/%s?message=reviewed' % novelty.id
            )
        form_values = self._form_values(
            employee, events, post=self._novelty_form_post(novelty),
        )
        form_values['hiring_request'] = novelty
        return request.render(
            'bo_hiring_automation_portal.portal_hiring_request_new',
            form_values,
        )

    def _hiring_request_record(self, novelty_id):
        novelty = self._hiring_novelty_env().search([
            ('id', '=', novelty_id),
        ] + self._hiring_request_domain(), limit=1)
        if not novelty:
            raise AccessError(_('You are not allowed to open this hiring request.'))
        return novelty

    def _hiring_applicant(self, novelty, applicant_id):
        if not novelty.hr_job_id:
            raise AccessError(_('This hiring request has no job position yet.'))
        applicant = request.env['hr.applicant'].sudo().with_context(active_test=False).search([
            ('id', '=', applicant_id),
            ('job_id', '=', novelty.hr_job_id.id),
        ], limit=1)
        if not applicant:
            raise AccessError(_('You are not allowed to open this application.'))
        return applicant

    def _hiring_stages(self, novelty):
        if not novelty.hr_job_id:
            return request.env['hr.recruitment.stage']
        return request.env['hr.recruitment.stage'].sudo().search([
            '|',
            ('job_ids', '=', False),
            ('job_ids', 'in', novelty.hr_job_id.ids),
        ], order='sequence, id')

    def _applicant_message(self, applicant):
        if applicant.bo_hiring_rejection_reason:
            return applicant.bo_hiring_rejection_reason
        draft = html2plaintext(applicant.bo_hiring_feedback_draft or '').strip()
        if draft:
            return draft
        return applicant.bo_hiring_interview_notes or ''

    def _applicant_chosen_feedback(self, applicant):
        """Chosen message only; never reuse the rejection draft."""
        chosen = applicant._bo_hiring_resolve_chosen_feedback(
            applicant.bo_hiring_chosen_feedback,
            rejection_html=applicant.bo_hiring_feedback_draft,
        )
        stored = (applicant.bo_hiring_chosen_feedback or '').strip()
        if chosen and chosen != stored:
            applicant.sudo().write({'bo_hiring_chosen_feedback': chosen})
        return chosen

    def _portal_interview_comments(self, applicant):
        """All interviewer comments for the applicant (newest first)."""
        Comment = request.env['bo.hiring.interview.comment'].sudo()
        return Comment.search([
            ('applicant_id', '=', applicant.id),
        ], order='date desc, id desc')

    def _portal_interview_comment_for_user(self, applicant):
        """Latest interviewer comment written by the current portal user."""
        Comment = request.env['bo.hiring.interview.comment'].sudo()
        return Comment.search([
            ('applicant_id', '=', applicant.id),
            ('interviewer_id', '=', request.env.user.id),
        ], order='date desc, id desc', limit=1)

    def _save_portal_interview_comment(self, applicant, comment):
        """Store portal interview feedback on interviewer comments, not notes."""
        text = (comment or '').strip()
        Comment = request.env['bo.hiring.interview.comment'].sudo()
        if not text:
            return Comment.browse()
        existing = self._portal_interview_comment_for_user(applicant)
        values = {
            'comment': text,
            'date': fields.Datetime.now(),
            'interviewer_id': request.env.user.id,
        }
        if existing:
            existing.write(values)
            return existing
        return Comment.create({
            'applicant_id': applicant.id,
            **values,
        })

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>/applications'],
        type='http', auth='user', website=True, sitemap=False,
    )
    def portal_hiring_applications(self, novelty_id, **kwargs):
        novelty = self._hiring_request_record(novelty_id)
        applicants = request.env['hr.applicant'].sudo().with_context(active_test=False)
        if novelty.hr_job_id:
            applicants = applicants.search([
                ('job_id', '=', novelty.hr_job_id.id),
            ], order='bo_hiring_score desc, id desc')
        values = self._prepare_portal_layout_values()
        values.update({
            'hiring_request': novelty,
            'applicants': applicants,
            'page_name': 'hiring_request',
        })
        return request.render('bo_hiring_automation_portal.portal_hiring_applications', values)

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>/applications/<int:applicant_id>'],
        type='http', auth='user', website=True, sitemap=False,
    )
    def portal_hiring_application(self, novelty_id, applicant_id, **kwargs):
        novelty = self._hiring_request_record(novelty_id)
        applicant = self._hiring_applicant(novelty, applicant_id)
        values = self._prepare_portal_layout_values()
        values.update({
            'hiring_request': novelty,
            'applicant': applicant,
            'page_name': 'hiring_request',
        })
        return request.render('bo_hiring_automation_portal.portal_hiring_application', values)

    def _portal_generate_chosen_feedback(self, applicant, force=False):
        """Call AI to fill Chosen feedback; always returns plain text."""
        applicant = applicant.sudo()
        applicant.with_context(
            bo_hiring_skip_group_check=True,
        ).action_bo_hiring_draft_chosen_feedback(force=force)
        applicant.invalidate_recordset(['bo_hiring_chosen_feedback'])
        return self._applicant_chosen_feedback(applicant)

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>/applications/<int:applicant_id>/feedback/generate-chosen'],
        type='http', auth='user', website=True, sitemap=False,
        methods=['POST'], csrf=True,
    )
    def portal_hiring_generate_chosen_feedback(self, novelty_id, applicant_id, **post):
        """Generate Chosen feedback via AI when the portal user picks Chosen."""
        force = str(post.get('force') or '').lower() in ('1', 'true', 'yes')
        applicant = request.env['hr.applicant']
        try:
            novelty = self._hiring_request_record(novelty_id)
            applicant = self._hiring_applicant(novelty, applicant_id)
            chosen = self._portal_generate_chosen_feedback(
                applicant,
                force=force,
            )
            payload = {
                'ok': True,
                'chosen_feedback': chosen or '',
            }
        except (AccessError, UserError, ValueError) as exc:
            fallback = ''
            if len(applicant) == 1:
                fallback = applicant._bo_hiring_default_chosen_feedback()
            payload = {
                'ok': False,
                'error': str(exc),
                'chosen_feedback': fallback,
            }
        except Exception:
            _logger.exception(
                'Portal chosen feedback generation failed for applicant %s',
                applicant.id if len(applicant) == 1 else applicant_id,
            )
            fallback = ''
            if len(applicant) == 1:
                fallback = applicant._bo_hiring_default_chosen_feedback()
            payload = {
                'ok': False,
                'error': _('Could not generate the chosen feedback. Try again.'),
                'chosen_feedback': fallback,
            }
        return request.make_json_response(payload)

    @http.route(
        ['/my/hiring-requests/<int:novelty_id>/applications/<int:applicant_id>/feedback'],
        type='http', auth='user', website=True, sitemap=False,
        methods=['GET', 'POST'], csrf=True,
    )
    def portal_hiring_application_feedback(self, novelty_id, applicant_id, **post):
        novelty = self._hiring_request_record(novelty_id)
        applicant = self._hiring_applicant(novelty, applicant_id)
        error = None
        saved = post.get('saved')
        notice = None
        if request.httprequest.method == 'POST':
            outcome = post.get('bo_hiring_selection_outcome') or ''
            notes = (
                post.get('bo_hiring_interview_comment')
                or post.get('bo_hiring_interview_notes')
                or ''
            ).strip()
            message = (post.get('bo_hiring_rejection_reason') or '').strip()
            chosen_feedback = (post.get('bo_hiring_chosen_feedback') or '').strip()
            stages = self._hiring_stages(novelty)
            stage = stages.filtered(lambda item: str(item.id) == (post.get('stage_id') or ''))[:1]
            allowed = ('selected', 'chosen', 'discarded', 'other')
            if outcome not in allowed:
                error = _('Choose selected, chosen, discarded or other.')
            elif post.get('stage_id') and not stage:
                error = _('Choose a valid stage.')
            elif outcome == 'chosen' and (
                not chosen_feedback
                or applicant._bo_hiring_chosen_looks_like_rejection(
                    chosen_feedback,
                    rejection_html=applicant.bo_hiring_feedback_draft,
                )
            ):
                # Generate (or refresh) Chosen feedback with AI before saving.
                try:
                    chosen_feedback = self._portal_generate_chosen_feedback(
                        applicant,
                        force=True,
                    )
                except Exception:
                    _logger.exception(
                        'Auto chosen feedback failed on save for applicant %s',
                        applicant.id,
                    )
                    chosen_feedback = applicant._bo_hiring_default_chosen_feedback()
                if not chosen_feedback:
                    error = _('Write the feedback for the chosen applicant.')
            elif outcome in ('discarded', 'other') and not message:
                error = _('Write the comments that will be sent to the applicant.')

            if not error:
                decision = 'rejected' if outcome in ('discarded', 'other') else (
                    'approved' if outcome in ('selected', 'chosen') else 'pending'
                )
                values = {
                    'bo_hiring_selection_outcome': outcome,
                    'bo_hiring_feedback_decision': decision,
                }
                if outcome == 'chosen':
                    values['bo_hiring_chosen_feedback'] = (
                        applicant._bo_hiring_resolve_chosen_feedback(
                            chosen_feedback,
                            rejection_html=applicant.bo_hiring_feedback_draft,
                        )
                    )
                if outcome in ('discarded', 'other'):
                    values['bo_hiring_rejection_reason'] = message
                if stage:
                    values['stage_id'] = stage.id
                    folded = 'fold' in stage._fields and stage.fold
                    if not folded and not applicant.active:
                        values['active'] = True
                        if 'refuse_reason_id' in applicant._fields:
                            values['refuse_reason_id'] = False
                # Skip discard auto-mail on write: portal reviews tone first, then sends.
                applicant.with_context(
                    bo_hiring_skip_discard_followup=True,
                ).write(values)
                self._save_portal_interview_comment(applicant, notes)
                notice = applicant._bo_hiring_apply_portal_selection()
                saved = True
        needs_draft = (
            not applicant.bo_hiring_feedback_draft
            or not (applicant.bo_hiring_chosen_feedback or '').strip()
            or applicant._bo_hiring_chosen_looks_like_rejection(
                applicant.bo_hiring_chosen_feedback,
                rejection_html=applicant.bo_hiring_feedback_draft,
            )
        )
        if request.httprequest.method == 'GET' and not error and needs_draft:
            try:
                applicant.with_context(
                    bo_hiring_skip_group_check=True,
                ).action_bo_hiring_draft_feedback()
                applicant.invalidate_recordset([
                    'bo_hiring_feedback_draft',
                    'bo_hiring_chosen_feedback',
                ])
            except (UserError, ValueError) as exc:
                error = str(exc)
        if error and request.httprequest.method == 'POST':
            applicant_message = post.get('bo_hiring_rejection_reason') or ''
            chosen_feedback = post.get('bo_hiring_chosen_feedback') or ''
            selected_stage_id = post.get('stage_id') or ''
            interview_comment = (
                post.get('bo_hiring_interview_comment')
                or post.get('bo_hiring_interview_notes')
                or ''
            )
            selected_outcome = post.get('bo_hiring_selection_outcome') or ''
        else:
            applicant_message = self._applicant_message(applicant)
            chosen_feedback = self._applicant_chosen_feedback(applicant)
            selected_stage_id = str(applicant.stage_id.id or '')
            user_comment = self._portal_interview_comment_for_user(applicant)
            interview_comment = user_comment.comment if user_comment else ''
            selected_outcome = applicant.bo_hiring_selection_outcome or ''
        values = self._prepare_portal_layout_values()
        values.update({
            'hiring_request': novelty,
            'applicant': applicant,
            'stages': self._hiring_stages(novelty),
            'applicant_message': applicant_message,
            'chosen_feedback': chosen_feedback,
            'selected_stage_id': selected_stage_id,
            'interview_comment': interview_comment,
            'interview_comments': self._portal_interview_comments(applicant),
            'selected_outcome': selected_outcome,
            'error': error,
            'notice': notice,
            'saved': saved,
            'page_name': 'hiring_request',
        })
        return request.render('bo_hiring_automation_portal.portal_hiring_application_feedback', values)
