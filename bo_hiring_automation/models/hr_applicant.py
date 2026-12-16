# -*- coding: utf-8 -*-

import base64
import json
import logging
import uuid
from datetime import timedelta
from io import BytesIO

from markupsafe import Markup, escape

from odoo import _, api, fields, models, Command
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

_logger = logging.getLogger(__name__)

from .hiring_common import (
    GROUP_MANAGER,
    check_hiring_user,
    ensure_object,
    match_hiring_workflow_stage,
)
from .hr_job import PROCURADURIA_URL


class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    def write(self, vals):
        previously_hired = {applicant.id: bool(applicant.emp_id) for applicant in self}
        previous_outcome = {
            applicant.id: applicant.bo_hiring_selection_outcome for applicant in self
        }
        selection_fields = {
            'bo_hiring_selection_outcome',
            'bo_hiring_recommendation',
        }
        selection_changed = bool(selection_fields & set(vals or {}))
        result = super().write(vals)
        if 'emp_id' in vals:
            newly_hired = self.filtered(
                lambda applicant: applicant.emp_id and not previously_hired.get(applicant.id)
            )
            newly_hired._bo_hiring_mark_job_novelties_processed()
        # Backend / portal / AI: "Selected" → stage Selección.
        # "Chosen" must NOT go to Selección; it advances and discards others.
        if (
            selection_changed
            and not self.env.context.get('bo_hiring_skip_selection_stage')
        ):
            to_selection = self.filtered(
                lambda applicant: (
                    applicant.bo_hiring_selection_outcome == 'selected'
                    or (
                        applicant.bo_hiring_recommendation == 'selected'
                        and applicant.bo_hiring_selection_outcome not in (
                            'chosen',
                            'discarded',
                        )
                    )
                )
            )
            if to_selection:
                to_selection.with_context(
                    bo_hiring_skip_selection_stage=True,
                )._bo_hiring_move_to_selection()
        if (
            selection_changed
            and (vals or {}).get('bo_hiring_selection_outcome') == 'chosen'
            and not self.env.context.get('bo_hiring_skip_chosen_followup')
        ):
            chosen = self.filtered(
                lambda applicant: (
                    applicant.bo_hiring_selection_outcome == 'chosen'
                    and previous_outcome.get(applicant.id) != 'chosen'
                )
            )
            if chosen:
                chosen.with_context(
                    bo_hiring_skip_chosen_followup=True,
                    bo_hiring_skip_selection_stage=True,
                    bo_hiring_skip_discard_followup=True,
                )._bo_hiring_apply_chosen(send_communications=True)
        if (
            selection_changed
            and (vals or {}).get('bo_hiring_selection_outcome') in (
                'discarded',
                'other',
            )
            and not self.env.context.get('bo_hiring_skip_discard_followup')
        ):
            discarded = self.filtered(
                lambda applicant: (
                    applicant.bo_hiring_selection_outcome in ('discarded', 'other')
                    and previous_outcome.get(applicant.id) not in (
                        'discarded',
                        'other',
                    )
                )
            )
            if discarded:
                discarded.with_context(
                    bo_hiring_skip_discard_followup=True,
                    bo_hiring_skip_chosen_followup=True,
                    bo_hiring_skip_selection_stage=True,
                )._bo_hiring_apply_discarded_selection()
        return result

    def _inverse_partner_email(self):
        """Use the contract full name when the applicant name is still empty.

        Saving Correo electrónico creates the contact and refuses the write
        unless partner_name is set. That field is hidden on the Destiny form;
        Nombre completo on Datos del postulante is the name the user fills.
        """
        for applicant in self:
            if applicant.partner_name or applicant.partner_id:
                continue
            full_name = (applicant.bo_hiring_contract_full_name or '').strip()
            if full_name:
                applicant.partner_name = full_name
        return super()._inverse_partner_email()

    def _get_employee_create_vals(self):
        """Ensure Destiny Related Contact points to the applicant partner."""
        vals = super()._get_employee_create_vals()
        partner = self.partner_id
        if partner:
            vals['partner_id'] = partner.id
            if 'work_contact_id' in self.env['hr.employee']._fields:
                vals['work_contact_id'] = partner.id
            if 'address_home_id' in self.env['hr.employee']._fields:
                vals['address_home_id'] = partner.id
        return vals

    def _bo_hiring_mark_job_novelties_processed(self):
        """When hiring completes, mark the active approved novelty as processed."""
        Novelty = self.env['hr.novelty'].sudo()
        for applicant in self:
            if not applicant.job_id:
                continue
            novelties = applicant.job_id._bo_hiring_active_recruitment_novelties()
            for novelty in novelties:
                if novelty.state != 'approved':
                    continue
                novelty.write({'state': 'processed'})
                novelty.message_post(
                    body=_(
                        'Hiring completed for %(applicant)s. '
                        'The recruitment request was set to Processed.'
                    ) % {
                        'applicant': applicant.partner_name or applicant.display_name,
                    },
                    subtype_xmlid='mail.mt_note',
                )
        return True

    bo_hiring_benefit_package_id = fields.Many2one(
        'bo.hiring.benefit.package',
        string='Benefit package',
        copy=False,
        check_company=True,
    )
    bo_hiring_onboarding_package_id = fields.Many2one(
        'bo.hiring.onboarding.package',
        string='Onboarding package',
        copy=False,
        check_company=True,
        help='Pack of onboarding documents (attachments and signature items) to send.',
    )
    bo_hiring_onboarding_meeting_datetime = fields.Datetime(
        string='Onboarding meeting',
        copy=False,
    )
    bo_hiring_onboarding_meeting_link = fields.Char(
        string='Onboarding meeting link',
        copy=False,
    )
    bo_hiring_workflow_stage = fields.Selection(
        [
            ('new', 'New'),
            ('preselection', 'Preselection'),
            ('selection', 'Selection'),
            ('leader_interview', 'Leader interview'),
            ('decision', 'Decision making'),
            ('feedback_rejected', 'Feedback to not selected'),
            ('tendisc', 'TenDISC'),
            ('offer', 'Offer'),
            ('contract', 'Hiring'),
            ('onboarding', 'Onboarding'),
            ('unknown', 'Other'),
        ],
        string='Hiring workflow stage',
        compute='_compute_bo_hiring_workflow_stage',
        help='Mapped from the recruitment stage name to show the right action buttons.',
    )
    bo_hiring_score = fields.Float(string='AI Score', readonly=True, copy=False)
    bo_hiring_rank_reason = fields.Text(string='Ranking Reason', readonly=True, copy=False)
    bo_hiring_recommendation = fields.Selection(
        [
            ('pending', 'Pending'),
            ('selected', 'Selected'),
            ('backup', 'Backup'),
            ('discard', 'Not recommended'),
        ],
        string='AI Recommendation',
        default='pending',
        copy=False,
    )
    bo_hiring_feedback_draft = fields.Html(string='Feedback Draft', sanitize=True, copy=False)
    bo_hiring_feedback_subject = fields.Char(
        string='Feedback email subject',
        copy=False,
        help='Subject line suggested by AI for the rejection / not-selected email.',
    )
    bo_hiring_chosen_feedback = fields.Text(
        string='Chosen feedback',
        copy=False,
        help='Message sent to the applicant when the selection is Chosen. '
             'Editable before sending.',
    )
    bo_hiring_survey_link = fields.Char(string='Survey Link', copy=False)
    bo_hiring_survey_user_input_id = fields.Many2one(
        'survey.user_input',
        string='Survey Response',
        copy=False,
        help='Participation linked to this applicant for the mandatory hiring survey. '
             'Used by the AI Ten DISC report so answers are not searched only by email.',
    )
    bo_hiring_onboarding_html = fields.Html(string='Onboarding Pack', sanitize=True, copy=False)
    bo_hiring_interview_event_id = fields.Many2one(
        'calendar.event',
        string='Interview',
        copy=False,
        readonly=True,
    )
    bo_hiring_interview_feedback_ready = fields.Boolean(
        string='Interview Feedback Drafted',
        copy=False,
        readonly=True,
    )
    bo_hiring_interview_notes = fields.Text(
        string='Interview Notes',
        copy=False,
    )
    bo_hiring_interview_comment_ids = fields.One2many(
        'bo.hiring.interview.comment',
        'applicant_id',
        string='Interviewer comments',
        copy=False,
    )
    bo_hiring_feedback_decision = fields.Selection(
        [
            ('pending', 'Pending'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Feedback Decision',
        default='pending',
        copy=False,
    )
    bo_hiring_selection_outcome = fields.Selection(
        [
            ('selected', 'Selected'),
            ('chosen', 'Chosen'),
            ('discarded', 'Discarded'),
            ('other', 'Other'),
        ],
        string='Selection',
        copy=False,
    )
    bo_hiring_rejection_reason = fields.Text(
        string='Rejection Reason',
        copy=False,
    )
    bo_hiring_rejection_review = fields.Text(
        string='Rejection Review',
        readonly=True,
        copy=False,
    )
    bo_hiring_not_selected_notified = fields.Boolean(
        string='Not Selected Notice Sent',
        copy=False,
        readonly=True,
    )
    bo_hiring_ethical_state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('blocked', 'Blocked'),
            ('sent', 'Sent'),
        ],
        string='Feedback Review',
        default='draft',
        copy=False,
    )
    bo_hiring_ethical_notes = fields.Text(string='Ethical Review Notes', readonly=True, copy=False)
    bo_hiring_survey_report = fields.Html(string='Survey Report', sanitize=True, readonly=True, copy=False)
    bo_hiring_survey_report_json = fields.Text(
        string='Survey Report JSON',
        readonly=True,
        copy=False,
        help='Structured AI payload used to render the Ten DISC HTML/PDF report.',
    )
    bo_hiring_survey_suitable = fields.Selection(
        [
            ('pending', 'Pending'),
            ('suitable', 'Suitable'),
            ('not_suitable', 'Not suitable'),
        ],
        string='Survey Fit',
        default='pending',
        readonly=True,
        copy=False,
    )
    bo_hiring_offer_prepared = fields.Boolean(
        string='Offer Prepared',
        readonly=True,
        copy=False,
    )
    bo_hiring_offer_template_id = fields.Many2one(
        'sign.template',
        string='Offer Sign template',
        copy=False,
        help='Sign template used the last time the offer was prepared.',
    )
    bo_hiring_offer_sign_request_id = fields.Many2one(
        'sign.request',
        string='Offer Sign request',
        copy=False,
        readonly=True,
    )
    bo_hiring_offer_body = fields.Html(
        string='Offer letter preview',
        sanitize=True,
        copy=False,
        help='Internal preview of the Destiny offer letter. The applicant signs '
             'the PDF via Sign; this HTML is not emailed.',
    )
    bo_hiring_background_state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('clear', 'Clear'),
            ('records', 'Records found'),
        ],
        string='Background Check',
        default='pending',
        copy=False,
    )
    bo_hiring_survey_done = fields.Boolean(
        string='Survey Completed',
        compute='_compute_bo_hiring_survey_done',
    )
    bo_hiring_survey_invite_sent = fields.Boolean(
        string='Survey invitation sent',
        copy=False,
        help='True after the survey invitation email was posted and queued.',
    )
    bo_hiring_process_stage = fields.Selection(
        [
            ('new', 'Application received'),
            ('ranked', 'Ranked'),
            ('interview', 'Interview'),
            ('feedback', 'Requester feedback'),
            ('survey', 'Survey'),
            ('offer', 'Offer'),
            ('hired', 'Hiring'),
            ('discarded', 'Discarded'),
        ],
        string='Hiring Process',
        compute='_compute_bo_hiring_process_stage',
    )

    @api.depends('stage_id', 'stage_id.name')
    def _compute_bo_hiring_workflow_stage(self):
        for applicant in self:
            applicant.bo_hiring_workflow_stage = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )

    @api.depends(
        'emp_id',
        'stage_id',
        'bo_hiring_score',
        'bo_hiring_recommendation',
        'bo_hiring_interview_event_id',
        'bo_hiring_feedback_decision',
        'bo_hiring_interview_feedback_ready',
        'bo_hiring_selection_outcome',
        'bo_hiring_ethical_state',
        'bo_hiring_survey_done',
        'bo_hiring_survey_suitable',
        'bo_hiring_offer_prepared',
    )
    def _compute_bo_hiring_process_stage(self):
        for applicant in self:
            stage = applicant.stage_id
            hired = bool(applicant.emp_id)
            if stage and 'hired_stage' in stage._fields and stage.hired_stage:
                hired = True
            discarded = (
                applicant.bo_hiring_recommendation == 'discard'
                or applicant.bo_hiring_selection_outcome == 'discarded'
                or applicant.bo_hiring_feedback_decision == 'rejected'
            )
            if hired:
                applicant.bo_hiring_process_stage = 'hired'
            elif discarded:
                applicant.bo_hiring_process_stage = 'discarded'
            elif applicant.bo_hiring_offer_prepared:
                applicant.bo_hiring_process_stage = 'offer'
            elif (
                applicant.bo_hiring_survey_done
                or applicant.bo_hiring_survey_suitable in ('suitable', 'not_suitable')
            ):
                applicant.bo_hiring_process_stage = 'survey'
            elif (
                applicant.bo_hiring_feedback_decision != 'pending'
                or applicant.bo_hiring_ethical_state in ('approved', 'sent', 'blocked')
                or applicant.bo_hiring_interview_feedback_ready
            ):
                applicant.bo_hiring_process_stage = 'feedback'
            elif applicant.bo_hiring_interview_event_id:
                applicant.bo_hiring_process_stage = 'interview'
            elif applicant.bo_hiring_score:
                applicant.bo_hiring_process_stage = 'ranked'
            else:
                applicant.bo_hiring_process_stage = 'new'

    @api.depends(
        'job_id',
        'job_id.bo_hiring_survey_id',
        'partner_id',
        'email_from',
        'bo_hiring_survey_user_input_id',
        'bo_hiring_survey_user_input_id.state',
    )
    def _compute_bo_hiring_survey_done(self):
        UserInput = self.env['survey.user_input'].sudo()
        for applicant in self:
            linked = applicant.bo_hiring_survey_user_input_id
            if linked and linked.state == 'done':
                applicant.bo_hiring_survey_done = True
                continue
            survey = applicant.job_id.bo_hiring_survey_id
            if not survey:
                applicant.bo_hiring_survey_done = False
                continue
            domain = [('survey_id', '=', survey.id), ('state', '=', 'done')]
            if applicant.partner_id:
                domain.append(('partner_id', '=', applicant.partner_id.id))
            elif applicant.email_from:
                domain.append(('email', '=', applicant.email_from))
            else:
                applicant.bo_hiring_survey_done = False
                continue
            applicant.bo_hiring_survey_done = bool(UserInput.search_count(domain))

    def _bo_hiring_cv_text(self):
        self.ensure_one()
        chunks = []
        if self.description:
            chunks.append(self.description)
        if 'applicant_skill_ids' in self._fields:
            skills = self.applicant_skill_ids.mapped('skill_id.name')
            if skills:
                chunks.append('Skills: %s' % ', '.join(skills))
        attachments = self.env['ir.attachment'].search([
            ('res_model', '=', 'hr.applicant'),
            ('res_id', '=', self.id),
        ])
        for attachment in attachments:
            text = attachment.index_content or ''
            if text:
                chunks.append(text[:8000])
        return '\n\n'.join(chunks)[:20000]

    def _bo_hiring_assert_survey_done(self):
        just_done = self.env.context.get('bo_hiring_survey_just_done')
        for applicant in self:
            if not applicant.job_id.bo_hiring_survey_id:
                raise UserError(_(
                    'Set the mandatory survey on job "%s" before preparing an offer.'
                ) % (applicant.job_id.display_name or applicant.display_name))
            # Skip the computed search right after _mark_done: searching
            # survey.user_input flushes the same row and can raise
            # SerializationFailure under concurrent updates.
            if just_done:
                continue
            if not applicant.bo_hiring_survey_done:
                raise UserError(_(
                    'Applicant "%s" must complete the survey "%s" before the offer. '
                    'This step cannot be skipped.'
                ) % (
                    applicant.partner_name or applicant.display_name,
                    applicant.job_id.bo_hiring_survey_id.display_name,
                ))

    def action_bo_hiring_sync_linkedin(self):
        """Publish the job vacancy on LinkedIn (job form / explicit call)."""
        check_hiring_user(self.env)
        for applicant in self:
            job = applicant.job_id
            if not job:
                raise UserError(_('Set a job position before syncing with LinkedIn.'))
            if not (job.bo_hiring_linkedin_text or '').strip():
                job.action_bo_hiring_generate_publication()
            job.action_bo_hiring_share_linkedin()
        return True

    def action_bo_hiring_reject(self):
        """Reject/archive via Destiny refuse flow (reason + partner wizard)."""
        check_hiring_user(self.env)
        return self.archive_applicant()

    def _bo_hiring_mark_rejected_flags(self):
        """Persist discard/rejection flags used by the hiring workflow."""
        self.with_context(bo_hiring_skip_discard_followup=True).write({
            'bo_hiring_selection_outcome': 'discarded',
            'bo_hiring_feedback_decision': 'rejected',
            'bo_hiring_recommendation': 'discard',
        })

    def _bo_hiring_ensure_rejection_feedback_draft(self):
        """Generate AI rejection HTML/subject when the draft is still empty."""
        self.ensure_one()
        if (self.bo_hiring_feedback_draft or '').strip():
            return True
        try:
            self.with_context(
                bo_hiring_skip_group_check=True,
            ).action_bo_hiring_draft_feedback()
        except Exception:
            _logger.exception(
                'Could not draft AI rejection feedback for applicant %s', self.id,
            )
            return False
        return bool((self.bo_hiring_feedback_draft or '').strip())

    def _bo_hiring_send_rejection_email(self, prefer_feedback_draft=False):
        """Send the rejection / not-selected email once per applicant."""
        self.ensure_one()
        if self.bo_hiring_not_selected_notified:
            return False
        email = (
            (self.email_from or '').strip()
            or (self.partner_id.email if self.partner_id else '')
            or ''
        ).strip()
        if not email:
            self.message_post(
                body=_('Rejection email was not sent because this applicant has no email.'),
                subtype_xmlid='mail.mt_note',
            )
            return False
        if prefer_feedback_draft:
            self._bo_hiring_ensure_rejection_feedback_draft()
        draft_html = (self.bo_hiring_feedback_draft or '').strip()
        if draft_html and self._bo_hiring_rejection_looks_like_chosen(
            draft_html, chosen_text=self.bo_hiring_chosen_feedback,
        ):
            _logger.warning(
                'Rejection feedback draft for applicant %s looked like a chosen message; '
                'using the not-selected template instead.',
                self.id,
            )
            draft_html = ''
        use_feedback = bool(draft_html) and (
            prefer_feedback_draft
            or not (self.bo_hiring_rejection_reason or '').strip()
        )
        chosen_tpl = self.env.ref(
            'bo_hiring_automation.mail_template_applicant_chosen_feedback',
            raise_if_not_found=False,
        )
        if use_feedback:
            template = self._bo_hiring_mail_template(
                'bo_hiring_automation.feedback_mail_template_id',
                'bo_hiring_automation.mail_template_applicant_feedback',
            )
            if chosen_tpl and template == chosen_tpl:
                template = self.env.ref(
                    'bo_hiring_automation.mail_template_applicant_feedback',
                    raise_if_not_found=False,
                )
            if not template:
                raise UserError(_('Configure the feedback email template.'))
        else:
            template = self._bo_hiring_mail_template(
                'bo_hiring_automation.rejection_mail_template_id',
                'bo_hiring_automation.mail_template_applicant_not_selected',
            )
            if chosen_tpl and template == chosen_tpl:
                template = self.env.ref(
                    'bo_hiring_automation.mail_template_applicant_not_selected',
                    raise_if_not_found=False,
                )
            if not template:
                raise UserError(_('Configure the not-selected email template.'))
        subject_override = (self.bo_hiring_feedback_subject or '').strip() or None
        self._bo_hiring_post_applicant_mail(
            template,
            subject_override=subject_override if use_feedback else None,
        )
        self.bo_hiring_not_selected_notified = True
        if use_feedback:
            self.bo_hiring_ethical_state = 'sent'
        self.message_post(
            body=_('Rejection email sent to the applicant.'),
            subtype_xmlid='mail.mt_note',
        )
        return True

    def _bo_hiring_archive_rejected(self):
        """Archive the applicant after rejection (idempotent)."""
        to_archive = self.filtered('active')
        if to_archive:
            to_archive.write({'active': False})
        for applicant in self:
            applicant.message_post(
                body=_('Applicant archived after rejection.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def _bo_hiring_reject_send_and_archive(self, prefer_feedback_draft=False):
        """Mark rejected, send the rejection email and archive the applicant."""
        for applicant in self:
            applicant._bo_hiring_mark_rejected_flags()
            try:
                applicant._bo_hiring_send_rejection_email(
                    prefer_feedback_draft=prefer_feedback_draft,
                )
            except UserError as error:
                applicant.message_post(
                    body=_('Rejection email failed: %s. The applicant will still be archived.') % (
                        error.args[0] if error.args else error
                    ),
                    subtype_xmlid='mail.mt_note',
                )
            applicant._bo_hiring_archive_rejected()
        return True

    def _bo_hiring_find_workflow_stage(self, workflow_key):
        """Find an hr.recruitment.stage matching the Hiring Automation workflow key."""
        self.ensure_one()
        Stage = self.env['hr.recruitment.stage'].sudo()
        domain = []
        if self.job_id:
            domain = [
                '|',
                ('job_ids', '=', False),
                ('job_ids', 'in', self.job_id.ids),
            ]
        stages = Stage.search(domain, order='sequence, id')
        for stage in stages:
            if match_hiring_workflow_stage(stage.name or '') == workflow_key:
                return stage
        # Fallback: any stage with that workflow label (job-specific filter empty).
        if domain:
            for stage in Stage.search([], order='sequence, id'):
                if match_hiring_workflow_stage(stage.name or '') == workflow_key:
                    return stage
        return Stage.browse()

    def _bo_hiring_move_to_preselection_after_rank(self):
        """Move ranked applicants to Preselection when still in an early stage."""
        early_stages = ('new', 'unknown', 'preselection')
        for applicant in self:
            if not applicant.bo_hiring_score:
                continue
            current = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )
            if current not in early_stages:
                continue
            stage = applicant._bo_hiring_find_workflow_stage('preselection')
            if not stage or applicant.stage_id == stage:
                continue
            applicant.stage_id = stage
            applicant.message_post(
                body=_('Applicant moved to stage "%s" after ranking.') % (
                    stage.display_name,
                ),
                subtype_xmlid='mail.mt_note',
            )

    def _bo_hiring_move_to_selection(self, reason=None):
        """Move selected applicants to the Selection (Selección) stage.

        Only advances applicants from earlier stages (new, unknown,
        preselection); never moves back an applicant already at or past
        Selection.
        """
        allowed_from = (
            'new',
            'unknown',
            'preselection',
        )
        for applicant in self:
            current = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )
            if current not in allowed_from:
                continue
            stage = applicant._bo_hiring_find_workflow_stage('selection')
            if not stage or applicant.stage_id == stage:
                continue
            if applicant.stage_id and applicant.stage_id.sequence >= stage.sequence:
                continue
            applicant.stage_id = stage
            body = _('Applicant moved to stage "%s" after being selected.') % (
                stage.display_name,
            )
            if reason:
                body = '%s %s' % (body, reason)
            applicant.message_post(body=body, subtype_xmlid='mail.mt_note')

    def _bo_hiring_move_to_leader_interview(self, reason=None):
        """Move to Entrevista con Líderes only from Selección.

        Scheduling an interview from any other stage leaves the applicant where
        they are (e.g. Preselección, Tendisc, Oferta).
        """
        for applicant in self:
            current = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )
            if current != 'selection':
                continue
            stage = applicant._bo_hiring_find_workflow_stage('leader_interview')
            if not stage or applicant.stage_id == stage:
                continue
            applicant.stage_id = stage
            body = _(
                'Applicant moved to stage "%s" after scheduling the interview.'
            ) % stage.display_name
            if reason:
                body = '%s %s' % (body, reason)
            applicant.message_post(body=body, subtype_xmlid='mail.mt_note')

    def _bo_hiring_move_to_tendisc(self, reason=None):
        """Move chosen applicants to TenDISC (next step after Chosen)."""
        allowed_from = (
            'new',
            'unknown',
            'preselection',
            'selection',
            'leader_interview',
            'decision',
            'tendisc',
            'feedback_rejected',
        )
        for applicant in self:
            current = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )
            if current not in allowed_from:
                continue
            stage = applicant._bo_hiring_find_workflow_stage('tendisc')
            if not stage or applicant.stage_id == stage:
                continue
            applicant.stage_id = stage
            body = _(
                'Applicant moved to stage "%s" after being chosen.'
            ) % stage.display_name
            if reason:
                body = '%s %s' % (body, reason)
            applicant.message_post(body=body, subtype_xmlid='mail.mt_note')

    def _bo_hiring_move_to_offer(self, reason=None):
        """Move to Oferta after the mandatory survey is completed.

        Does not move applicants already past offer (contract, onboarding).
        """
        allowed_from = (
            'new',
            'unknown',
            'preselection',
            'selection',
            'leader_interview',
            'decision',
            'tendisc',
            'offer',
            'feedback_rejected',
        )
        for applicant in self:
            current = match_hiring_workflow_stage(
                applicant.stage_id.name if applicant.stage_id else '',
            )
            if current not in allowed_from:
                continue
            stage = applicant._bo_hiring_find_workflow_stage('offer')
            if not stage or applicant.stage_id == stage:
                continue
            applicant.stage_id = stage
            body = _(
                'Applicant moved to stage "%s" after completing the survey.'
            ) % stage.display_name
            if reason:
                body = '%s %s' % (body, reason)
            applicant.message_post(body=body, subtype_xmlid='mail.mt_note')

    def _bo_hiring_discard_other_applicants(self):
        """Mark remaining applicants on the same job as discarded and archive them."""
        self.ensure_one()
        if not self.job_id:
            return _('No job linked; other applicants were not discarded.')
        others = self.env['hr.applicant'].sudo().search([
            ('job_id', '=', self.job_id.id),
            ('id', '!=', self.id),
            ('active', '=', True),
        ])
        if not others:
            return _('No other active applicants to discard.')
        thanks_template = self._bo_hiring_mail_template(
            'bo_hiring_automation.thanks_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_thanks',
        )
        emailed = self.env['hr.applicant']
        for other in others:
            other.with_context(
                bo_hiring_skip_selection_stage=True,
                bo_hiring_skip_chosen_followup=True,
                bo_hiring_skip_discard_followup=True,
            ).write({
                'bo_hiring_selection_outcome': 'discarded',
                'bo_hiring_feedback_decision': 'rejected',
                'bo_hiring_recommendation': 'discard',
            })
            email = (
                (other.email_from or '').strip()
                or (other.partner_id.email if other.partner_id else '')
                or ''
            ).strip()
            if email and not other.bo_hiring_not_selected_notified:
                try:
                    # Prefer the AI rejection draft (body + subject), not the generic thanks mail.
                    sent = other._bo_hiring_send_rejection_email(
                        prefer_feedback_draft=True,
                    )
                    if sent:
                        emailed |= other
                    elif thanks_template and not other.bo_hiring_not_selected_notified:
                        other._bo_hiring_post_applicant_mail(thanks_template)
                        other.bo_hiring_not_selected_notified = True
                        emailed |= other
                except Exception:
                    _logger.exception(
                        'Rejection email failed for discarded applicant %s', other.id,
                    )
                    if (
                        thanks_template
                        and email
                        and not other.bo_hiring_not_selected_notified
                    ):
                        try:
                            other._bo_hiring_post_applicant_mail(thanks_template)
                            other.bo_hiring_not_selected_notified = True
                            emailed |= other
                        except Exception:
                            _logger.exception(
                                'Thanks fallback failed for applicant %s', other.id,
                            )
            other._bo_hiring_archive_rejected()
        summary = _(
            'Applicant was chosen. %(count)s other applicant(s) were discarded'
            '%(thanked)s.'
        ) % {
            'count': len(others),
            'thanked': (
                _(' (%s emailed)') % len(emailed) if emailed else ''
            ),
        }
        self.message_post(body=summary, subtype_xmlid='mail.mt_note')
        return summary

    def _bo_hiring_apply_discarded_selection(self):
        """Email and archive when Selection is set to Discarded/Other in backend."""
        for applicant in self:
            if applicant.bo_hiring_feedback_decision != 'rejected':
                applicant.with_context(
                    bo_hiring_skip_discard_followup=True,
                ).write({
                    'bo_hiring_feedback_decision': 'rejected',
                    'bo_hiring_recommendation': 'discard',
                })
            try:
                applicant._bo_hiring_send_rejection_email(prefer_feedback_draft=True)
            except UserError as error:
                applicant.message_post(
                    body=_('Rejection email failed: %s') % (
                        error.args[0] if error.args else error
                    ),
                    subtype_xmlid='mail.mt_note',
                )
            applicant._bo_hiring_archive_rejected()

    def _bo_hiring_apply_chosen(self, send_communications=False):
        """Advance Chosen applicant to TenDISC and discard the rest of the job."""
        for applicant in self:
            applicant._bo_hiring_move_to_tendisc()
            applicant._bo_hiring_discard_other_applicants()
            if not send_communications:
                continue
            try:
                if not (applicant.bo_hiring_chosen_feedback or '').strip():
                    applicant.bo_hiring_chosen_feedback = (
                        applicant._bo_hiring_default_chosen_feedback()
                    )
                applicant._bo_hiring_send_chosen_feedback()
            except UserError as error:
                applicant.message_post(body=str(error), subtype_xmlid='mail.mt_note')
            try:
                applicant._bo_hiring_send_choice_survey()
            except (UserError, ValueError) as error:
                applicant.message_post(body=str(error), subtype_xmlid='mail.mt_note')
            except Exception:
                _logger.exception(
                    'Survey send failed after choosing applicant %s', applicant.id,
                )
                applicant.message_post(
                    body=_('The applicant was chosen, but the survey could not be sent.'),
                    subtype_xmlid='mail.mt_note',
                )

    def action_bo_hiring_rank(self):
        if not self.env.context.get('bo_hiring_from_job_rank'):
            if not self.env.context.get('bo_hiring_skip_group_check'):
                check_hiring_user(self.env)
            missing_job = self.filtered(lambda applicant: not applicant.job_id)
            if missing_job:
                raise UserError(_('Applicant "%s" has no job.') % missing_job[0].display_name)
            return self.job_id.action_bo_hiring_rank_applicants()
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        allowed = {'pending', 'selected', 'backup', 'discard'}
        service = self.env['bo.ai.service']
        for applicant in self:
            if not applicant.job_id:
                raise UserError(_('Applicant "%s" has no job.') % applicant.display_name)
            # Already ranked: ensure stage before re-running AI.
            if applicant.bo_hiring_score >= 60.0:
                applicant._bo_hiring_move_to_selection()
            elif applicant.bo_hiring_score:
                applicant._bo_hiring_move_to_preselection_after_rank()
            result = ensure_object(service.generate_json(
                'bo_hiring.applicant_rank',
                context_data={
                    'job': applicant.job_id._bo_hiring_profile_payload(),
                    'applicant': {
                        'name': applicant.partner_name or applicant.display_name,
                        'email': applicant.email_from or '',
                        'cv_text': applicant._bo_hiring_cv_text(),
                    },
                },
                call_type='applicant_rank',
                res_model=applicant._name,
                res_id=applicant.id,
            ))
            _logger.info(
                'bo_hiring applicant_rank applicant=%s (%s) job=%s raw_result=%r',
                applicant.id,
                applicant.partner_name or applicant.display_name,
                applicant.job_id.id,
                result,
            )
            score = result.get('score') or 0
            try:
                score = float(score)
            except (TypeError, ValueError):
                score = 0.0
            recommendation = result.get('recommendation') or 'pending'
            if recommendation not in allowed:
                recommendation = 'pending'
            applicant.write({
                'bo_hiring_score': max(0.0, min(score, 100.0)),
                'bo_hiring_rank_reason': result.get('reason') or '',
                'bo_hiring_recommendation': recommendation,
            })
            applicant.message_post(
                body=_('AI score %(score).0f. %(reason)s') % {
                    'score': applicant.bo_hiring_score,
                    'reason': applicant.bo_hiring_rank_reason or '',
                },
                subtype_xmlid='mail.mt_note',
            )
            # Ranking completed: score >= 60 or AI selected goes straight to Selection.
            if recommendation == 'selected' or applicant.bo_hiring_score >= 60.0:
                applicant._bo_hiring_move_to_selection()
            else:
                applicant._bo_hiring_move_to_preselection_after_rank()
            _logger.info(
                'bo_hiring applicant_rank done applicant=%s score=%s recommendation=%s stage=%s',
                applicant.id,
                applicant.bo_hiring_score,
                recommendation,
                applicant.stage_id.display_name if applicant.stage_id else False,
            )
        return True

    def action_bo_hiring_send_survey(self):
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        for applicant in self:
            survey = applicant.job_id.bo_hiring_survey_id
            if not survey:
                raise UserError(_('Set the mandatory survey on the job first.'))
            email = (
                (applicant.email_from or '').strip()
                or (applicant.partner_id.email if applicant.partner_id else '')
                or ''
            ).strip()
            if not email:
                raise UserError(_('The applicant needs an email address.'))
            answer = survey.sudo()._create_answer(
                partner=applicant.partner_id,
                email=email,
                check_attempts=False,
            )
            applicant.write({
                'bo_hiring_survey_user_input_id': answer.id,
                'bo_hiring_survey_link': answer.get_start_url(),
                'bo_hiring_survey_invite_sent': True,
            })
            template = applicant._bo_hiring_mail_template(
                'bo_hiring_automation.survey_mail_template_id',
                'bo_hiring_automation.mail_template_applicant_survey',
            )
            if not template:
                raise UserError(_(
                    'Configure the survey invitation template in '
                    'Settings → Hiring Automation → Selection.'
                ))
            applicant._bo_hiring_post_applicant_mail(template)
        return True

    def _bo_hiring_line_answer(self, line):
        """Readable answer text for the AI survey report context."""
        if getattr(line, 'skipped', False):
            return ''
        parts = []
        suggested = line.suggested_answer_id
        if suggested:
            label = (
                suggested.value
                or getattr(suggested, 'display_name', '')
                or ''
            )
            if label:
                parts.append(label)
        for fname in (
            'value_char_box',
            'value_text_box',
            'value_numerical_box',
            'value_date',
            'value_datetime',
        ):
            if fname in line._fields and line[fname] not in (False, None, ''):
                parts.append(str(line[fname]))
        if 'answer_score' in line._fields and line.answer_score not in (False, None):
            parts.append('puntaje=%s' % line.answer_score)
        # Deduplicate while keeping order.
        unique = []
        for part in parts:
            text = (part or '').strip()
            if text and text not in unique:
                unique.append(text)
        return ' | '.join(unique)

    def _bo_hiring_suitable_flag(self, value):
        if isinstance(value, str):
            return value.strip().lower() in ('1', 'true', 'yes', 'si', 'sí', 'apto')
        return bool(value)

    def _bo_hiring_job_novelties(self):
        """Active approved recruitment novelties linked to the applicant job."""
        self.ensure_one()
        if not self.job_id:
            return self.env['hr.novelty']
        return self.job_id._bo_hiring_active_recruitment_novelties().sudo()

    def _bo_hiring_offer_user(self):
        """Hiring administrator who signs the company side of the offer."""
        self.ensure_one()
        group = self.env.ref(GROUP_MANAGER, raise_if_not_found=False)
        users = group.sudo().users.filtered('active') if group else self.env['res.users']
        for novelty in self._bo_hiring_job_novelties():
            requester = novelty.employee_id.user_id
            if requester and requester in users:
                return requester
        return users[:1]

    def _bo_hiring_auto_prepare_offer_enabled(self):
        """Whether a suitable survey should prepare the offer automatically."""
        return self.env['ir.config_parameter'].sudo().get_param(
            'bo_hiring_automation.auto_prepare_offer', 'False',
        ) in ('True', 'true', '1')

    def _bo_hiring_auto_prepare_offer(self):
        self.ensure_one()
        if self.bo_hiring_offer_prepared:
            return True
        if not self._bo_hiring_auto_prepare_offer_enabled():
            self.message_post(
                body=_(
                    'The applicant is suitable for the job. '
                    'Automatic offer preparation is disabled in Hiring Automation '
                    'settings; use Prepare Offer when ready.'
                ),
                subtype_xmlid='mail.mt_note',
            )
            return False
        if not self._bo_hiring_offer_user():
            raise UserError(_(
                'The applicant is suitable, but no Hiring Automation '
                'administrator was found to prepare the offer.'
            ))
        return self.sudo().with_context(
            bo_hiring_auto_offer=True,
        ).action_bo_hiring_prepare_offer()

    def _bo_hiring_survey_score_bar_width(self, score):
        try:
            value = float(score or 0)
        except (TypeError, ValueError):
            value = 0.0
        return int(max(0, min(100, round(value))))

    def _bo_hiring_tendisc_range_style(self, item):
        """CSS positions for expected-range band and score marker (0-100 scale)."""
        try:
            expected_min = float(item.get('expected_min') or 0)
        except (TypeError, ValueError):
            expected_min = 0.0
        try:
            expected_max = float(item.get('expected_max') or 0)
        except (TypeError, ValueError):
            expected_max = 0.0
        score = self._bo_hiring_survey_score_bar_width(item.get('score'))
        left = max(0.0, min(100.0, expected_min))
        right = max(0.0, min(100.0, expected_max))
        if right < left:
            left, right = right, left
        width = max(0.0, right - left)
        return {
            'expected_left': int(round(left)),
            'expected_width': int(round(width)),
            'score_left': score,
            'bar_width': score,
        }

    def _bo_hiring_prepare_tendisc_dimension_list(self, items):
        prepared = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            row = dict(item)
            row.update(self._bo_hiring_tendisc_range_style(row))
            if isinstance(row.get('dimensions'), list):
                dims = []
                for dim in row['dimensions']:
                    if not isinstance(dim, dict):
                        continue
                    dim_row = dict(dim)
                    dim_row.update(self._bo_hiring_tendisc_range_style(dim_row))
                    dims.append(dim_row)
                row['dimensions'] = dims
            prepared.append(row)
        return prepared

    def _bo_hiring_tendisc_report_values(self, result, user_input=None):
        """Normalize AI JSON into values for the Ten DISC HTML template."""
        self.ensure_one()
        result = result if isinstance(result, dict) else {}
        candidate = dict(result.get('candidate') or {})
        summary = dict(result.get('summary') or {})
        candidate.setdefault(
            'name',
            self.partner_name or self.display_name or '',
        )
        candidate.setdefault('process', self.job_id.name or '')
        if not candidate.get('identification'):
            candidate['identification'] = (
                self.bo_hiring_contract_identification
                or (self.partner_id.vat if self.partner_id else '')
                or ''
            )
        if not candidate.get('date') and user_input:
            done_at = getattr(user_input, 'end_datetime', False) or user_input.create_date
            if done_at:
                candidate['date'] = fields.Datetime.to_string(done_at)
        if not candidate.get('profile'):
            candidate['profile'] = summary.get('profile_evaluated') or ''
        try:
            fit = float(summary.get('fit_percent') or 0)
        except (TypeError, ValueError):
            fit = 0.0
        summary['fit_percent'] = fit
        recommendation = (summary.get('recommendation') or '').strip().lower()
        if recommendation not in (
            'not_recommended',
            'recommended_with_suggestions',
            'recommended',
        ):
            if fit <= 50:
                recommendation = 'not_recommended'
            elif fit >= 76:
                recommendation = 'recommended'
            else:
                recommendation = 'recommended_with_suggestions'
        summary['recommendation'] = recommendation
        return {
            'candidate': candidate,
            'summary': summary,
            'personality': self._bo_hiring_prepare_tendisc_dimension_list(
                result.get('personality'),
            ),
            'competencies': self._bo_hiring_prepare_tendisc_dimension_list(
                result.get('competencies'),
            ),
            'risk_details': self._bo_hiring_prepare_tendisc_dimension_list(
                result.get('risk_details'),
            ),
            'descriptive': result.get('descriptive') or {},
            'interview_questions': result.get('interview_questions') or [],
        }

    def _bo_hiring_render_tendisc_report_html(self, result, user_input=None):
        """Render the structured Ten DISC-like HTML report from AI JSON."""
        self.ensure_one()
        # Backward compatibility if an older agent still returns report_html.
        legacy_html = (result or {}).get('report_html') if isinstance(result, dict) else ''
        if legacy_html and not (
            isinstance(result, dict)
            and (result.get('summary') or result.get('personality'))
        ):
            return Markup(legacy_html)
        values = self._bo_hiring_tendisc_report_values(result, user_input=user_input)
        html = self.env['ir.qweb']._render(
            'bo_hiring_automation.bo_hiring_tendisc_report',
            values,
        )
        return Markup(self._bo_hiring_fix_utf8_mojibake(str(html)))

    def _bo_hiring_load_tendisc_report_payload(self):
        """Load stored AI JSON for the Ten DISC report."""
        self.ensure_one()
        raw = (self.bo_hiring_survey_report_json or '').strip()
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError, json.JSONDecodeError):
            _logger.warning(
                'Invalid Ten DISC survey JSON on applicant %s', self.id,
            )
            return {}
        return data if isinstance(data, dict) else {}

    def _bo_hiring_tendisc_pdf_values(self):
        """Values for the downloadable Ten DISC PDF (logo + AI payload)."""
        self.ensure_one()
        payload = self._bo_hiring_load_tendisc_report_payload()
        values = self._bo_hiring_tendisc_report_values(payload)
        company = (
            self.company_id
            or (self.job_id.company_id if self.job_id else False)
            or self.env.company
        )
        values.update({
            'docs': self,
            'company': company,
            'company_name': company.display_name if company else '',
            'logo_data_uri': self._bo_hiring_offer_logo_data_uri(company),
        })
        return values

    def _bo_hiring_find_survey_user_input(self, finished_id=None):
        """Resolve the survey participation linked to this applicant."""
        self.ensure_one()
        UserInput = self.env['survey.user_input'].sudo()
        survey = self.job_id.bo_hiring_survey_id
        user_input = UserInput.browse()
        if finished_id:
            user_input = UserInput.browse(finished_id).exists()
            if user_input and survey and user_input.survey_id != survey:
                user_input = UserInput.browse()
        if not user_input and self.bo_hiring_survey_user_input_id:
            linked = self.bo_hiring_survey_user_input_id.sudo()
            if linked and (not survey or linked.survey_id == survey):
                user_input = linked
        if not user_input and survey:
            domain = [('survey_id', '=', survey.id), ('state', '=', 'done')]
            if self.partner_id:
                domain.append(('partner_id', '=', self.partner_id.id))
            elif self.email_from:
                domain.append(('email', '=', self.email_from))
            else:
                return UserInput.browse()
            user_input = UserInput.search(domain, order='id desc', limit=1)
        return user_input

    def _bo_hiring_survey_answer_payload(self, user_input):
        """Build question/answer rows for the AI agent."""
        self.ensure_one()
        lines = []
        for line in user_input.user_input_line_ids.sorted('id'):
            answer = self._bo_hiring_line_answer(line)
            if not answer and getattr(line, 'skipped', False):
                continue
            question = line.question_id
            lines.append({
                'question': question.title if question else '',
                'question_type': question.question_type if question else '',
                'answer': answer,
                'skipped': bool(getattr(line, 'skipped', False)),
            })
        return lines

    def action_bo_hiring_survey_report(self):
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        self._bo_hiring_assert_survey_done()
        service = self.env['bo.ai.service']
        finished_id = self.env.context.get('bo_hiring_finished_user_input_id')
        for applicant in self:
            user_input = applicant._bo_hiring_find_survey_user_input(
                finished_id=finished_id,
            )
            if not user_input:
                raise UserError(_(
                    'No completed survey was found for "%s". '
                    'Link the Survey Response on the applicant or complete the survey.'
                ) % (applicant.partner_name or applicant.display_name))
            if user_input.state != 'done':
                raise UserError(_(
                    'The linked survey for "%s" is not completed yet.'
                ) % (applicant.partner_name or applicant.display_name))
            lines = applicant._bo_hiring_survey_answer_payload(user_input)
            answered = [row for row in lines if (row.get('answer') or '').strip()]
            if not answered:
                raise UserError(_(
                    'The survey linked to "%s" has no usable answers for the AI report. '
                    'Open the Survey Response and confirm the answers were saved.'
                ) % (applicant.partner_name or applicant.display_name))
            result = ensure_object(service.generate_json(
                'bo_hiring.survey_report',
                context_data={
                    'job': applicant.job_id._bo_hiring_profile_payload(),
                    'applicant': {
                        'name': applicant.partner_name or applicant.display_name,
                        'email': applicant.email_from or '',
                        'identification': (
                            applicant.bo_hiring_contract_identification
                            or (
                                applicant.partner_id.vat
                                if applicant.partner_id else ''
                            )
                        ),
                        'cv_text': applicant._bo_hiring_cv_text(),
                    },
                    'survey': {
                        'id': user_input.id,
                        'survey_name': user_input.survey_id.display_name or '',
                        'answer_count': len(answered),
                        'total_lines': len(lines),
                    },
                    'answers': lines,
                },
                call_type='survey_report',
                res_model=applicant._name,
                res_id=applicant.id,
            ))
            suitable = applicant._bo_hiring_suitable_flag(result.get('suitable'))
            report_html = applicant._bo_hiring_render_tendisc_report_html(
                result,
                user_input=user_input,
            )
            applicant.write({
                'bo_hiring_survey_user_input_id': user_input.id,
                'bo_hiring_survey_report': report_html or '',
                'bo_hiring_survey_report_json': json.dumps(
                    result if isinstance(result, dict) else {},
                    ensure_ascii=False,
                ),
                'bo_hiring_survey_suitable': 'suitable' if suitable else 'not_suitable',
            })
            if applicant.bo_hiring_survey_report:
                applicant.message_post(
                    body=applicant.bo_hiring_survey_report,
                    subtype_xmlid='mail.mt_note',
                )
        return True

    def action_bo_hiring_download_tendisc_pdf(self):
        """Generate the AI report if needed, then download the Ten DISC PDF."""
        check_hiring_user(self.env)
        self.ensure_one()
        if not self.bo_hiring_survey_report_json:
            self.action_bo_hiring_survey_report()
        if not self.bo_hiring_survey_report_json:
            raise UserError(_(
                'No hay datos del informe Ten DISC para "%s". '
                'Complete la encuesta y genere el Survey Report primero.'
            ) % (self.partner_name or self.display_name))
        return self.env.ref(
            'bo_hiring_automation.action_report_bo_hiring_tendisc',
        ).report_action(self)

    def action_bo_hiring_schedule_interview(self):
        check_hiring_user(self.env)
        self.ensure_one()
        if not self.job_id:
            raise UserError(_('Applicant "%s" has no job.') % self.display_name)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Schedule Interview'),
            'res_model': 'bo.hiring.interview.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_applicant_id': self.id},
        }

    def _bo_hiring_recruitment_partners(self):
        """Requesters of all linked novelties plus the applicant."""
        self.ensure_one()
        partners = self.partner_id
        novelties = self._bo_hiring_job_novelties()
        users = self.env['res.users']
        for novelty in novelties:
            if novelty.employee_id.user_id:
                users |= novelty.employee_id.user_id
            creator = novelty.hr_novelty_job_id.create_uid or novelty.create_uid
            if creator and not creator._is_superuser():
                users |= creator
        partners |= users.partner_id
        return partners, novelties

    def _bo_hiring_interview_template(self):
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param('bo_hiring_automation.interview_mail_template_id')
        try:
            template_id = int(template_id) if template_id else 0
        except (TypeError, ValueError):
            template_id = 0
        template = self.env['mail.template'].browse(template_id).exists()
        if not template:
            template = self.env.ref(
                'bo_hiring_automation.mail_template_interview_invitation',
                raise_if_not_found=False,
            )
        if not template:
            raise UserError(_('Configure the interview invitation template.'))
        return template

    def _bo_hiring_discuss_meeting_vals(self):
        """Build access_token + videocall_location for an Odoo Discuss meeting.

        videocall_location is a stored computed field without inverse; the UI sets
        it from JS. From Python we must pass both values at create/_write time so
        /calendar/join_videocall/<token> can resolve the event.
        """
        Calendar = self.env['calendar.event']
        if 'videocall_location' not in Calendar._fields:
            return {}
        route = getattr(Calendar, 'DISCUSS_ROUTE', 'calendar/join_videocall')
        if hasattr(Calendar, 'get_discuss_videocall_location'):
            location = Calendar.get_discuss_videocall_location()
            token = location.rstrip('/').split('/')[-1]
        else:
            token = uuid.uuid4().hex
            location = '%s/%s/%s' % (Calendar.get_base_url(), route, token)
        vals = {'videocall_location': location}
        if 'access_token' in Calendar._fields:
            vals['access_token'] = token
        return vals

    def _bo_hiring_ensure_interview_link(self, event):
        """Persist the Odoo Discuss meeting URL on the calendar event."""
        self.ensure_one()
        if not event or 'videocall_location' not in event._fields:
            return ''
        event.invalidate_recordset(['videocall_location', 'access_token'])
        if event.videocall_location and (
            'access_token' not in event._fields or event.access_token
        ):
            return event.videocall_location
        vals = self._bo_hiring_discuss_meeting_vals()
        if not vals:
            return ''
        # Bypass the computed-field guard; assignment outside compute does not store.
        event._write(vals)
        event.invalidate_recordset(['videocall_location', 'access_token'])
        return event.videocall_location or vals.get('videocall_location') or ''

    def _bo_hiring_interview_invite_partners(self, extra_users=None):
        """Applicant contact + users chosen in the wizard (no auto requesters)."""
        self.ensure_one()
        partners = self.env['res.partner']
        if self.partner_id:
            partners |= self.partner_id
        extra_users = extra_users or self.env['res.users']
        partners |= extra_users.partner_id
        return partners

    def _bo_hiring_interview_recipient_emails(self, invite_partners):
        """Unique emails: applicant + invited users only."""
        self.ensure_one()
        emails = set()
        for email in (
            self.email_from,
            self.partner_id.email if self.partner_id else False,
        ):
            if email and str(email).strip():
                emails.add(str(email).strip())
        for partner in invite_partners:
            if self.partner_id and partner.id == self.partner_id.id:
                continue
            if partner.email and str(partner.email).strip():
                emails.add(str(partner.email).strip())
        return emails

    def _bo_hiring_append_interview_link(self, body):
        """Ensure the Discuss meeting URL is present even if the template omits it.

        Manual template edits and noupdate records often leave an old body without
        videocall_location; the link is still generated on the calendar event.
        """
        self.ensure_one()
        event = self.bo_hiring_interview_event_id
        link = (event.videocall_location or '').strip() if event else ''
        if not link:
            return body or ''
        body_text = body or ''
        if link in body_text:
            return body_text
        block = Markup(
            '<p>%(label)s '
            '<a href="%(link)s">%(link)s</a></p>'
        ) % {
            'label': escape(_('Meeting link:')),
            'link': link,
        }
        return Markup(body_text) + block

    def _bo_hiring_send_interview_invitation(self, invite_partners=None):
        """Send one invitation email to the applicant and wizard invitees together."""
        self.ensure_one()
        template = self._bo_hiring_interview_template()
        invite_partners = invite_partners or self.env['res.partner']
        # Ensure related event fields are loaded after the meeting link was written.
        self.invalidate_recordset(['bo_hiring_interview_event_id'])
        if self.bo_hiring_interview_event_id:
            self.bo_hiring_interview_event_id.invalidate_recordset(
                ['videocall_location', 'access_token', 'start'],
            )
        body = self._bo_hiring_append_interview_link(
            template._render_field('body_html', self.ids)[self.id],
        )
        subject = template._render_field('subject', self.ids)[self.id] or _(
            'Interview invitation'
        )
        emails = self._bo_hiring_interview_recipient_emails(invite_partners)
        if not emails:
            raise UserError(_(
                'No email address found for the applicant or invited users.'
            ))
        # Chatter log only: do not notify partners (that would duplicate the mail).
        self.message_post(
            body=Markup(body or ''),
            subject=subject,
            message_type='comment',
            subtype_xmlid='mail.mt_note',
            partner_ids=[],
            mail_auto_delete=False,
        )
        novelties = self._bo_hiring_job_novelties()
        if novelties:
            novelties.message_post(
                body=Markup(body or ''),
                subject=subject,
                subtype_xmlid='mail.mt_note',
            )
        # One mail.mail with every recipient in email_to.
        template.send_mail(
            self.id,
            force_send=True,
            email_values={
                'email_to': ', '.join(sorted(emails)),
                'recipient_ids': [],
                'partner_ids': [(6, 0, [])],
                'auto_delete': False,
                'body_html': body,
                'subject': subject,
            },
        )

    def action_bo_hiring_create_interview(self, start, duration, extra_users=None):
        """Create the calendar interview for the applicant and selected users."""
        check_hiring_user(self.env)
        self.ensure_one()
        if not start:
            raise UserError(_('Set the interview date.'))
        hours = duration or 1.0
        if hours <= 0:
            raise UserError(_('The interview duration must be greater than zero.'))
        extra_users = extra_users or self.env['res.users']
        invite_partners = self._bo_hiring_interview_invite_partners(extra_users)
        calendar_partners = invite_partners | self.env.user.partner_id
        stop = fields.Datetime.to_datetime(start) + timedelta(hours=hours)
        event_vals = {
            'name': _('Interview: %s') % (self.partner_name or self.display_name),
            'start': start,
            'stop': stop,
            'duration': hours,
            'applicant_id': self.id,
            'bo_hiring_interview': True,
            'partner_ids': [(6, 0, calendar_partners.ids)],
            'user_id': self.env.user.id,
        }
        event_vals.update(self._bo_hiring_discuss_meeting_vals())
        event = self.env['calendar.event'].with_context(no_mail_to_attendees=True).create(
            event_vals,
        )
        self.bo_hiring_interview_event_id = event.id
        self._bo_hiring_ensure_interview_link(event)
        self._bo_hiring_send_interview_invitation(invite_partners=invite_partners)
        # Only if currently in Selección → Entrevista con Líderes de áreas.
        self._bo_hiring_move_to_leader_interview()
        try:
            self.with_context(
                bo_hiring_skip_group_check=True,
            ).action_bo_hiring_draft_feedback()
        except (UserError, ValueError) as error:
            self.message_post(
                body=_('The interview was scheduled, but the feedback draft could not be created: %s') % error,
                subtype_xmlid='mail.mt_note',
            )
        except Exception:
            _logger.exception(
                'Feedback draft failed while scheduling the interview for applicant %s',
                self.id,
            )
            self.message_post(
                body=_('The interview was scheduled, but the feedback draft could not be created.'),
                subtype_xmlid='mail.mt_note',
            )
        return event

    @api.model
    def _cron_bo_hiring_interview_feedback(self):
        """After an interview ends, draft the applicant feedback."""
        events = self.env['calendar.event'].search([
            ('bo_hiring_interview', '=', True),
            ('applicant_id', '!=', False),
            ('stop', '<=', fields.Datetime.now()),
            ('applicant_id.bo_hiring_interview_feedback_ready', '=', False),
        ])
        for event in events:
            applicant = event.applicant_id
            try:
                applicant.action_bo_hiring_draft_feedback()
                applicant.bo_hiring_interview_feedback_ready = True
            except Exception:
                _logger.exception(
                    'Interview feedback draft failed for applicant %s', applicant.id,
                )

    def _bo_hiring_normalize_feedback_text(self, text):
        """Plain lowercase text used to compare chosen vs rejection drafts."""
        return ' '.join(html2plaintext(str(text or '')).strip().lower().split())

    def _bo_hiring_chosen_looks_like_rejection(self, chosen_text, rejection_html=None):
        """True when chosen feedback is empty, copied from, or written as a rejection."""
        chosen = self._bo_hiring_normalize_feedback_text(chosen_text)
        if not chosen:
            return True
        rejection = self._bo_hiring_normalize_feedback_text(
            rejection_html if rejection_html is not None else self.bo_hiring_feedback_draft
        )
        if rejection and (
            chosen == rejection
            or chosen in rejection
            or rejection in chosen
        ):
            return True
        rejection_markers = (
            'lamentamos',
            'no has sido seleccion',
            'no fuiste seleccion',
            'no has sido elegid',
            'no fuiste elegid',
            'no continuar',
            'no avanzará',
            'no avanzara',
            'no serás seleccion',
            'no sera seleccion',
            'no será seleccion',
            'no pudimos seleccionarte',
            'not been selected',
            'will not continue',
            'will not be moving forward',
            'unfortunately',
        )
        chosen_markers = (
            'felicit',
            'nos complace',
            'has sido elegid',
            'fuiste elegid',
            'has sido seleccion',
            'fuiste seleccion',
            'continuar con el proceso',
            'siguientes pasos',
            'chosen',
            'congratulations',
            'pleased to',
            'selected to continue',
        )
        has_rejection = any(marker in chosen for marker in rejection_markers)
        has_chosen = any(marker in chosen for marker in chosen_markers)
        return has_rejection and not has_chosen

    def _bo_hiring_rejection_looks_like_chosen(self, rejection_html, chosen_text=None):
        """True when rejection HTML is empty, copied from chosen, or written as acceptance."""
        rejection = self._bo_hiring_normalize_feedback_text(rejection_html)
        if not rejection:
            return True
        chosen = self._bo_hiring_normalize_feedback_text(
            chosen_text if chosen_text is not None else self.bo_hiring_chosen_feedback
        )
        if chosen and (
            rejection == chosen
            or rejection in chosen
            or chosen in rejection
        ):
            return True
        rejection_markers = (
            'lamentamos',
            'no has sido seleccion',
            'no fuiste seleccion',
            'no fue seleccion',
            'no has sido elegid',
            'no fuiste elegid',
            'no fue elegid',
            'no continuar',
            'no avanzará',
            'no avanzara',
            'no serás seleccion',
            'no sera seleccion',
            'no será seleccion',
            'no pudimos seleccionarte',
            'en esta ocasión no',
            'en esta ocasion no',
            'not been selected',
            'will not continue',
            'will not be moving forward',
            'unfortunately',
        )
        chosen_markers = (
            'felicit',
            'nos complace',
            'has sido elegid',
            'fuiste elegid',
            'fue elegid',
            'has sido seleccion',
            'fuiste seleccion',
            'continuar con el proceso',
            'avanzar en el proceso',
            'siguientes pasos',
            'chosen',
            'congratulations',
            'pleased to',
            'selected to continue',
        )
        has_rejection = any(marker in rejection for marker in rejection_markers)
        has_chosen = any(marker in rejection for marker in chosen_markers)
        return has_chosen and not has_rejection

    def _bo_hiring_default_rejection_html(self):
        """Fallback rejection HTML when the AI returns an invalid or acceptance-like draft."""
        self.ensure_one()
        name = escape(self.partner_name or self.display_name or _('postulante'))
        job_name = escape(self.job_id.name or '')
        if job_name:
            return Markup(
                '<p>Hola %s,</p>'
                '<p>Gracias por su interés y participación en el proceso para '
                '<strong>%s</strong>. En esta ocasión no continuaremos con su '
                'postulación.</p>'
                '<p>Agradecemos el tiempo invertido y le deseamos mucho éxito.</p>'
            ) % (name, job_name)
        return Markup(
            '<p>Hola %s,</p>'
            '<p>Gracias por su interés y participación en el proceso. '
            'En esta ocasión no continuaremos con su postulación.</p>'
            '<p>Agradecemos el tiempo invertido y le deseamos mucho éxito.</p>'
        ) % name

    def _bo_hiring_extract_chosen_feedback(self, result, rejection_html=None):
        """Read chosen feedback from several possible AI JSON keys."""
        if not isinstance(result, dict):
            return ''
        keys = (
            'chosen_text',
            'chosenText',
            'chosen_feedback',
            'chosen_html',
            'selected_text',
            'selection_text',
            'mensaje_elegido',
            'elegido',
            # Keep generic "chosen" last: models sometimes reuse it for other data.
            'chosen',
        )
        lowered = {
            str(key).strip().lower(): value
            for key, value in result.items()
        }
        for key in keys:
            value = result.get(key)
            if value in (None, False, ''):
                value = lowered.get(key.lower())
            if value in (None, False, ''):
                continue
            text = html2plaintext(str(value)).strip()
            if not text:
                continue
            if self._bo_hiring_chosen_looks_like_rejection(text, rejection_html):
                continue
            return text
        return ''

    def _bo_hiring_default_chosen_feedback(self):
        """Fallback chosen message when the AI omits chosen_text."""
        self.ensure_one()
        name = self.partner_name or self.display_name or _('applicant')
        job = self.job_id.name or _('the position')
        return _(
            'Hello %(name)s,\n\n'
            'Thank you for taking part in the selection process for %(job)s. '
            'We are pleased to let you know that you have been chosen to continue. '
            'We will contact you soon with the next steps.\n\n'
            'Best regards.'
        ) % {
            'name': name,
            'job': job,
        }

    def _bo_hiring_resolve_chosen_feedback(self, chosen_text=None, rejection_html=None):
        """Return a valid chosen message, never a rejection copy."""
        self.ensure_one()
        text = (chosen_text if chosen_text is not None else self.bo_hiring_chosen_feedback) or ''
        text = html2plaintext(str(text)).strip()
        if self._bo_hiring_chosen_looks_like_rejection(text, rejection_html):
            return self._bo_hiring_default_chosen_feedback()
        return text

    def action_bo_hiring_draft_chosen_feedback(self, force=False):
        """Generate/refresh only the Chosen congratulations message via AI."""
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        service = self.env['bo.ai.service']
        for applicant in self:
            current = (applicant.bo_hiring_chosen_feedback or '').strip()
            if (
                not force
                and current
                and not applicant._bo_hiring_chosen_looks_like_rejection(
                    current,
                    rejection_html=applicant.bo_hiring_feedback_draft,
                )
            ):
                continue
            try:
                result = ensure_object(service.generate_json(
                    'bo_hiring.chosen_feedback',
                    context_data={
                        'applicant': applicant.partner_name or applicant.display_name,
                        'job': applicant.job_id.name or '',
                        'notes': applicant.bo_hiring_rank_reason or '',
                        'required_keys': ['chosen_text'],
                    },
                    call_type='chosen_feedback',
                    res_model=applicant._name,
                    res_id=applicant.id,
                ))
            except Exception:
                _logger.exception(
                    'Chosen feedback AI draft failed for applicant %s',
                    applicant.id,
                )
                result = {}
            chosen_text = applicant._bo_hiring_extract_chosen_feedback(
                result,
                rejection_html=applicant.bo_hiring_feedback_draft,
            )
            chosen_text = applicant._bo_hiring_resolve_chosen_feedback(
                chosen_text or applicant._bo_hiring_default_chosen_feedback(),
                rejection_html=applicant.bo_hiring_feedback_draft,
            )
            applicant.write({'bo_hiring_chosen_feedback': chosen_text})
        return True

    def action_bo_hiring_draft_feedback(self):
        if not self.env.context.get('bo_hiring_skip_group_check'):
            check_hiring_user(self.env)
        service = self.env['bo.ai.service']
        for applicant in self:
            reason = ''
            if 'reason_id' in applicant._fields and applicant.reason_id:
                reason = applicant.reason_id.display_name
            if not reason and (
                applicant.bo_hiring_selection_outcome in ('discarded', 'other')
                or applicant.bo_hiring_feedback_decision == 'rejected'
            ):
                reason = _('Another profile was selected for the vacancy.')
            result = ensure_object(service.generate_json(
                'bo_hiring.feedback_draft',
                context_data={
                    'applicant': applicant.partner_name or applicant.display_name,
                    'job': applicant.job_id.name or '',
                    'reason': reason,
                    'notes': applicant.bo_hiring_rank_reason or '',
                    'required_keys': ['html', 'chosen_text', 'subject'],
                },
                call_type='feedback_draft',
                res_model=applicant._name,
                res_id=applicant.id,
            ))
            rejection_html = (
                result.get('html')
                or result.get('rejection_html')
                or result.get('rejection')
                or ''
            )
            feedback_subject = (
                result.get('subject')
                or result.get('email_subject')
                or result.get('asunto')
                or ''
            )
            if isinstance(feedback_subject, str):
                feedback_subject = feedback_subject.strip()
            else:
                feedback_subject = ''
            if not feedback_subject:
                job_name = applicant.job_id.name or ''
                feedback_subject = (
                    _('Actualización de su postulación para %s') % job_name
                    if job_name
                    else _('Actualización de su postulación')
                )
            chosen_text = applicant._bo_hiring_extract_chosen_feedback(
                result,
                rejection_html=rejection_html,
            )
            if not chosen_text:
                _logger.warning(
                    'Feedback draft for applicant %s omitted/invalid chosen_text; keys=%s',
                    applicant.id,
                    list(result.keys()) if isinstance(result, dict) else type(result),
                )
                chosen_text = applicant._bo_hiring_default_chosen_feedback()
            else:
                chosen_text = applicant._bo_hiring_resolve_chosen_feedback(
                    chosen_text,
                    rejection_html=rejection_html,
                )
            if applicant._bo_hiring_rejection_looks_like_chosen(
                rejection_html, chosen_text=chosen_text,
            ):
                _logger.warning(
                    'Feedback draft for applicant %s returned invalid/acceptance-like '
                    'rejection HTML; using fallback rejection text.',
                    applicant.id,
                )
                rejection_html = applicant._bo_hiring_default_rejection_html()
            applicant.write({
                'bo_hiring_feedback_draft': rejection_html,
                'bo_hiring_feedback_subject': feedback_subject,
                'bo_hiring_chosen_feedback': chosen_text,
                'bo_hiring_ethical_state': 'draft',
                'bo_hiring_ethical_notes': False,
            })
        return True

    def action_bo_hiring_ethical_review(self):
        check_hiring_user(self.env)
        service = self.env['bo.ai.service']
        for applicant in self:
            if not applicant.bo_hiring_feedback_draft:
                raise UserError(_('Draft the feedback before the ethical review.'))
            result = ensure_object(service.generate_json(
                'bo_hiring.feedback_ethics',
                context_data={'html': applicant.bo_hiring_feedback_draft},
                call_type='feedback_ethics',
                res_model=applicant._name,
                res_id=applicant.id,
            ))
            approved = bool(result.get('approved'))
            revised = result.get('revised_html') or applicant.bo_hiring_feedback_draft
            applicant.write({
                'bo_hiring_feedback_draft': revised,
                'bo_hiring_ethical_state': 'approved' if approved else 'blocked',
                'bo_hiring_ethical_notes': result.get('notes') or '',
            })
            applicant.message_post(
                body=_('Ethical review: %(state)s. %(notes)s') % {
                    'state': applicant.bo_hiring_ethical_state,
                    'notes': applicant.bo_hiring_ethical_notes or '',
                },
                subtype_xmlid='mail.mt_note',
            )
        return True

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

    def _bo_hiring_applicant_emails(self, extra_partners=None):
        """Unique recipient emails for applicant mails."""
        self.ensure_one()
        emails = set()
        if self.email_from and str(self.email_from).strip():
            emails.add(str(self.email_from).strip())
        if self.partner_id and self.partner_id.email:
            emails.add(self.partner_id.email.strip())
        for partner in (extra_partners or self.env['res.partner']):
            if partner.email and str(partner.email).strip():
                emails.add(str(partner.email).strip())
        return emails

    def _bo_hiring_post_applicant_mail(
        self,
        template,
        extra_partners=None,
        attachment_ids=None,
        subject_override=None,
    ):
        """Post the template on the applicant chatter and keep a real mail.mail."""
        self.ensure_one()
        emails = self._bo_hiring_applicant_emails(extra_partners=extra_partners)
        if not emails:
            raise UserError(_('The applicant has no email.'))

        body = template._render_field('body_html', self.ids)[self.id]
        subject = (subject_override or '').strip() or template._render_field(
            'subject', self.ids
        )[self.id] or _(
            'Application update'
        )
        company = self.company_id or self.env.company
        email_from = (
            company.email_formatted
            or self.env.user.email_formatted
            or template.email_from
        )

        # Chatter history (always visible), without depending on notification routing.
        post_values = {
            'body': Markup(body or ''),
            'subject': subject,
            'message_type': 'comment',
            'subtype_xmlid': 'mail.mt_comment',
            'mail_auto_delete': False,
            'email_from': email_from,
        }
        if attachment_ids:
            post_values['attachment_ids'] = attachment_ids
        partners = self.partner_id
        if extra_partners:
            partners |= extra_partners
        if partners:
            post_values['partner_ids'] = partners.ids
        self.sudo().message_post(**post_values)

        # Explicit outgoing emails so they appear under Technical → Email.
        Mail = self.env['mail.mail'].sudo()
        attachment_cmds = (
            [(6, 0, list(attachment_ids))] if attachment_ids else False
        )
        for email_to in emails:
            mail_vals = {
                'subject': subject,
                'body_html': body or '',
                'email_from': email_from,
                'email_to': email_to,
                'auto_delete': False,
                'model': self._name,
                'res_id': self.id,
            }
            if attachment_cmds:
                mail_vals['attachment_ids'] = attachment_cmds
            Mail.create(mail_vals).send()
        return body, subject

    def _bo_hiring_open_vacancies(self):
        self.ensure_one()
        job = self.job_id
        if not job or 'no_of_recruitment' not in job._fields:
            return 1
        count = int(job.no_of_recruitment or 0)
        return count if count > 0 else 1

    def _bo_hiring_survey_already_sent(self):
        """True only after a successful invitation mail, not just a draft answer."""
        self.ensure_one()
        return bool(self.bo_hiring_survey_invite_sent)

    def _bo_hiring_review_rejection_reason(self, reason):
        """Polish the rejection text. Return send flag, polished text and notes."""
        self.ensure_one()
        service = self.env['bo.ai.service']
        result = ensure_object(service.generate_json(
            'bo_hiring.rejection_tone',
            context_data={
                'applicant': self.partner_name or self.display_name,
                'job': self.job_id.name or '',
                'reason': reason or '',
            },
            call_type='rejection_tone',
            res_model=self._name,
            res_id=self.id,
        ))
        polished = (result.get('polished') or '').strip()
        notes = (result.get('notes') or '').strip()
        send = bool(result.get('send')) and bool(polished)
        self.write({
            'bo_hiring_rejection_reason': polished,
            'bo_hiring_rejection_review': notes,
        })
        self.message_post(
            body=Markup('<p>%s</p><p>%s</p><p>%s</p><p>%s</p>') % (
                escape(_('Rejection review: %s') % (_('ready to send') if send else _('blocked'))),
                escape(_('Original: %s') % (reason or '')),
                escape(_('Polished: %s') % (polished or '')),
                escape(notes),
            ),
            subtype_xmlid='mail.mt_note',
        )
        return send

    def _bo_hiring_send_not_selected(self):
        self.ensure_one()
        template = self._bo_hiring_mail_template(
            'bo_hiring_automation.rejection_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_not_selected',
        )
        if not template:
            raise UserError(_('Configure the not-selected email template.'))
        if not self.email_from and not (self.partner_id and self.partner_id.email):
            raise UserError(_('The applicant has no email.'))
        self._bo_hiring_post_applicant_mail(template)
        self.message_post(
            body=_('The not-selected message was sent with the polished reason.'),
            subtype_xmlid='mail.mt_note',
        )

    def _bo_hiring_send_chosen_feedback(self):
        """Email the editable chosen-feedback text to the applicant."""
        self.ensure_one()
        body = (self.bo_hiring_chosen_feedback or '').strip()
        if not body:
            raise UserError(_('Write the chosen feedback before sending it.'))
        template = self._bo_hiring_mail_template(
            'bo_hiring_automation.chosen_feedback_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_chosen_feedback',
        )
        if not template:
            raise UserError(_('Configure the chosen-feedback email template.'))
        if not self.email_from and not (self.partner_id and self.partner_id.email):
            raise UserError(_('The applicant has no email.'))
        self._bo_hiring_post_applicant_mail(template)
        self.message_post(
            body=_('The chosen feedback was sent to the applicant.'),
            subtype_xmlid='mail.mt_note',
        )

    def _bo_hiring_notify_other_applicants(self):
        """Thank the other applicants when the single vacancy is filled."""
        self.ensure_one()
        template = self._bo_hiring_mail_template(
            'bo_hiring_automation.thanks_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_thanks',
        )
        if not template:
            raise UserError(_('Configure the thanks-for-participating email template.'))
        others = self.env['hr.applicant'].sudo().search([
            ('job_id', '=', self.job_id.id),
            ('id', '!=', self.id),
            ('active', '=', True),
            ('bo_hiring_not_selected_notified', '=', False),
        ])
        notified = self.env['hr.applicant']
        skipped = []
        for other in others:
            if not other.email_from and not (other.partner_id and other.partner_id.email):
                skipped.append(other.partner_name or other.display_name)
                other.message_post(
                    body=_('The thanks message was not sent because this applicant has no email.'),
                    subtype_xmlid='mail.mt_note',
                )
                continue
            other._bo_hiring_post_applicant_mail(template)
            other.bo_hiring_not_selected_notified = True
            notified |= other
        summary = _(
            'One vacancy is open. %(count)s other applicant(s) were thanked for participating.'
        ) % {'count': len(notified)}
        if skipped:
            summary = '%s %s' % (
                summary,
                _('Without email: %s') % ', '.join(skipped),
            )
        self.message_post(body=summary, subtype_xmlid='mail.mt_note')
        _partners, novelties = self._bo_hiring_recruitment_partners()
        if novelties:
            novelties.message_post(body=summary, subtype_xmlid='mail.mt_note')
        return summary

    def _bo_hiring_send_choice_survey(self):
        """Send the job survey once when the applicant is chosen."""
        self.ensure_one()
        if self._bo_hiring_survey_already_sent():
            note = _('The survey was already sent.')
            self.message_post(body=note, subtype_xmlid='mail.mt_note')
            return note
        self.with_context(bo_hiring_skip_group_check=True).action_bo_hiring_send_survey()
        note = _('The survey was sent.')
        self.message_post(body=note, subtype_xmlid='mail.mt_note')
        return note

    def _bo_hiring_apply_portal_selection(self):
        """Continue the process after the requester saves the selection."""
        self.ensure_one()
        outcome = self.bo_hiring_selection_outcome
        labels = dict(self._fields['bo_hiring_selection_outcome']._description_selection(self.env))
        latest_comment = self.bo_hiring_interview_comment_ids[:1]
        portal_notes = (
            latest_comment.comment
            if latest_comment
            else (self.bo_hiring_interview_notes or '')
        )
        self.message_post(
            body=_('Portal selection: %(outcome)s. %(notes)s') % {
                'outcome': labels.get(outcome, outcome or ''),
                'notes': portal_notes,
            },
            subtype_xmlid='mail.mt_note',
        )
        try:
            if outcome in ('discarded', 'other'):
                reason = (
                    self.bo_hiring_rejection_reason
                    or portal_notes
                    or self.bo_hiring_interview_notes
                    or ''
                )
                send = self._bo_hiring_review_rejection_reason(reason)
                if not send:
                    self._bo_hiring_mark_rejected_flags()
                    self._bo_hiring_archive_rejected()
                    return _(
                        'The rejection was saved and the applicant was archived, '
                        'but the email was not sent. The tone review blocked the '
                        'message. See the chatter.'
                    )
                self._bo_hiring_reject_send_and_archive()
                return _(
                    'The rejection was reviewed, polished, emailed and the '
                    'applicant was archived.'
                )
            if outcome == 'chosen':
                # write() already advanced to TenDISC, discarded others and emailed.
                return _(
                    'The applicant was marked as Chosen, moved to the next step '
                    '(TenDISC), and the other applicants were discarded.'
                )
            if outcome == 'selected':
                # Shortlist: move to Selección; no survey/thanks/feedback yet.
                self._bo_hiring_move_to_selection()
                note = _(
                    'The applicant was marked as Selected and moved to Selection. '
                    'No email was sent; continue the process when Chosen is set.'
                )
                self.message_post(body=note, subtype_xmlid='mail.mt_note')
                return note
            return _('The selection was saved. No email was sent.')
        except (UserError, ValueError) as error:
            self.message_post(body=str(error), subtype_xmlid='mail.mt_note')
            return str(error)
        except Exception:
            _logger.exception(
                'Portal selection follow-up failed for applicant %s', self.id,
            )
            self.message_post(
                body=_('The selection was saved, but the follow-up could not be completed.'),
                subtype_xmlid='mail.mt_note',
            )
            return _('The selection was saved, but the follow-up could not be completed. See the chatter.')

    def action_bo_hiring_send_feedback(self):
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_('Only a Hiring Automation administrator can send the feedback.'))
        for applicant in self:
            if applicant.bo_hiring_selection_outcome == 'chosen':
                applicant._bo_hiring_send_chosen_feedback()
                continue
            if applicant.bo_hiring_ethical_state != 'approved':
                raise UserError(_(
                    'Feedback for "%s" is not approved. Run the ethical review again.'
                ) % (applicant.partner_name or applicant.display_name))
            # Rejection feedback: email the draft and archive the applicant.
            applicant._bo_hiring_reject_send_and_archive(prefer_feedback_draft=True)
        return True

    def _bo_hiring_assert_offer_ready(self):
        """Validate contract terms before opening/preparing the offer."""
        for applicant in self:
            missing = []
            if not applicant.bo_hiring_contract_type_id:
                missing.append(_('Contract type'))
            if not (applicant.bo_hiring_wage or 0.0) > 0:
                missing.append(_('Full wage'))
            start_date = applicant._bo_hiring_offer_start_date_set()
            if not start_date:
                missing.append(_('Availability / start date'))
            if (
                applicant.bo_hiring_needs_end_date
                and not applicant.bo_hiring_contract_end_date
            ):
                missing.append(_('Contract end date'))
            if (
                applicant.bo_hiring_needs_end_date
                and applicant.bo_hiring_contract_end_date
                and start_date
                and fields.Date.to_date(applicant.bo_hiring_contract_end_date)
                < fields.Date.to_date(start_date)
            ):
                raise UserError(_(
                    'The contract end date must be on or after the start date.'
                ))
            if not applicant.bo_hiring_payment_day:
                missing.append(_('Payment day'))
            if missing:
                raise UserError(_(
                    'Complete these fields in Contract terms before preparing '
                    'the offer:\n- %s'
                ) % '\n- '.join(missing))

    def action_bo_hiring_prepare_offer(self):
        """Open the offer wizard, or prepare immediately for auto-offer."""
        if self.env.context.get('bo_hiring_auto_offer'):
            return self._bo_hiring_prepare_offer_auto()
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_('Only a Hiring Automation administrator can prepare the offer.'))
        self.ensure_one()
        self._bo_hiring_assert_survey_done()
        self._bo_hiring_assert_offer_ready()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prepare Offer'),
            'res_model': 'bo.hiring.prepare.offer.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_applicant_id': self.id,
                'default_choose_template_manually': False,
                'default_template_id': False,
                'default_signer_user_id': (
                    self._bo_hiring_offer_user().id or self.env.user.id
                ),
            },
        }

    def _bo_hiring_default_offer_template(self):
        """Optional Sign override from settings. Empty = Destiny offer letter."""
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param('bo_hiring_automation.sign_template_id')
        try:
            template_id = int(template_id) if template_id else 0
        except (TypeError, ValueError):
            template_id = 0
        return self.env['sign.template'].browse(template_id).exists()

    def _bo_hiring_prepare_offer_auto(self):
        """Automatic path: settings Sign template, or Destiny letter if blank."""
        self._bo_hiring_assert_offer_ready()
        template = self._bo_hiring_default_offer_template()
        for applicant in self:
            applicant._bo_hiring_prepare_offer_with_template(
                template,
                signer=applicant._bo_hiring_offer_user(),
            )
        return True

    def _bo_hiring_offer_first_name(self):
        self.ensure_one()
        full_name = (
            self.bo_hiring_contract_full_name
            or self.partner_name
            or (self.partner_id.name if self.partner_id else '')
            or self.display_name
            or ''
        ).strip()
        return full_name.split()[0] if full_name else _('applicant')

    def _bo_hiring_format_money_cop(self, amount):
        """Format amounts like $ 4.900.000 for the offer letter."""
        value = int(round(float(amount or 0.0)))
        formatted = f'{value:,}'.replace(',', '.')
        return '$ %s' % formatted

    def _bo_hiring_format_date_es(self, date_value):
        """Spanish long date: 22 de junio de 2026."""
        if not date_value:
            return ''
        date_value = fields.Date.to_date(date_value)
        months = (
            '', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
            'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
        )
        return '%s de %s de %s' % (
            date_value.day,
            months[date_value.month],
            date_value.year,
        )

    def _bo_hiring_offer_start_date_set(self):
        """Start date explicitly set on the applicant or novelty (no today fallback)."""
        self.ensure_one()
        if 'availability' in self._fields and self.availability:
            return fields.Date.to_date(self.availability)
        for novelty in self._bo_hiring_job_novelties():
            start = novelty.start_of_work or getattr(novelty, 'start_date', False)
            if start:
                return fields.Date.to_date(start)
        return False

    def _bo_hiring_offer_start_date(self):
        """Prefer applicant availability, then novelty start of work."""
        self.ensure_one()
        return (
            self._bo_hiring_offer_start_date_set()
            or fields.Date.context_today(self)
        )

    def _bo_hiring_offer_end_date(self):
        """Prefer applicant contract end date, then novelty end date."""
        self.ensure_one()
        if self.bo_hiring_contract_end_date:
            return fields.Date.to_date(self.bo_hiring_contract_end_date)
        for novelty in self._bo_hiring_job_novelties():
            end = getattr(novelty, 'end_date', False)
            if end:
                return fields.Date.to_date(end)
        return False

    def _bo_hiring_offer_logo_data_uri(self, company):
        logo = company.logo if company else False
        if not logo:
            return ''
        if isinstance(logo, bytes):
            logo = logo.decode()
        return 'data:image/png;base64,%s' % logo

    def _bo_hiring_offer_wage_flex_lines(self):
        """Flexible / allowance lines for the salary block."""
        self.ensure_one()
        lines = []
        for flex in self.bo_hiring_flex_wage_ids:
            name = (
                flex.salary_rule_id.name
                if flex.salary_rule_id
                else (flex.description or _('Flexible wage'))
            )
            lines.append({
                'name': name,
                'amount': self._bo_hiring_format_money_cop(flex.amount),
            })
        return lines

    def _bo_hiring_offer_benefit_items(self):
        self.ensure_one()
        package = self.bo_hiring_benefit_package_id
        if not package:
            return []
        return [{
            'name': item.name,
            'description': (item.description or '').strip(),
        } for item in package.item_ids]

    def _bo_hiring_offer_letter_values(self):
        """Values for the Destiny offer letter QWeb template."""
        self.ensure_one()
        company = self.company_id or self.env.company
        city = (
            company.city
            or (company.partner_id.city if company.partner_id else '')
            or ''
        )
        contract_type = (
            self.bo_hiring_contract_type_id.name
            if self.bo_hiring_contract_type_id
            else _('to be defined')
        )
        start_date = self._bo_hiring_offer_start_date()
        end_date = self._bo_hiring_offer_end_date()
        wage_total = float(self.bo_hiring_wage or 0.0)
        wage_fixed = float(self.bo_hiring_fix_wage_amount or 0.0)
        show_wage_fixed = bool(wage_fixed) and round(wage_total, 2) != round(wage_fixed, 2)
        payment_day = self.bo_hiring_payment_day or '25'
        return {
            'logo_data_uri': self._bo_hiring_offer_logo_data_uri(company),
            'company_name': company.name or '',
            'city': city,
            'letter_date': self._bo_hiring_format_date_es(
                fields.Date.context_today(self),
            ),
            'applicant_first_name': self._bo_hiring_offer_first_name(),
            'wage_total': self._bo_hiring_format_money_cop(wage_total),
            'wage_fixed': (
                self._bo_hiring_format_money_cop(wage_fixed) if show_wage_fixed else ''
            ),
            'show_wage_fixed': show_wage_fixed,
            'wage_flex_lines': self._bo_hiring_offer_wage_flex_lines(),
            'contract_type': contract_type,
            'start_date': self._bo_hiring_format_date_es(start_date),
            'end_date': self._bo_hiring_format_date_es(end_date) if end_date else '',
            'payment_day': payment_day,
            'job_name': self.job_id.name or '',
            'benefit_items': self._bo_hiring_offer_benefit_items(),
        }

    @api.model
    def _bo_hiring_fix_utf8_mojibake(self, text):
        """Repair UTF-8 text wrongly decoded as Latin-1 (BogotÃ¡ → Bogotá)."""
        if not text or not isinstance(text, str):
            return text
        if 'Ã' not in text and 'Â' not in text:
            return text
        try:
            return text.encode('latin-1').decode('utf-8')
        except (UnicodeDecodeError, UnicodeEncodeError):
            return text

    def _bo_hiring_render_offer_html(self):
        """Build the base offer letter HTML from applicant/company data."""
        self.ensure_one()
        html = self.env['ir.qweb']._render(
            'bo_hiring_automation.bo_hiring_offer_letter',
            self._bo_hiring_offer_letter_values(),
        )
        return Markup(self._bo_hiring_fix_utf8_mojibake(str(html)))

    @api.model
    def _bo_hiring_get_pdf_page_count(self, pdf_datas_b64):
        """Return number of pages of a base64 PDF."""
        try:
            from odoo.tools.pdf import PdfFileReader
        except ImportError:
            from odoo.tools.pdf import PdfReader as PdfFileReader

        reader = PdfFileReader(BytesIO(base64.b64decode(pdf_datas_b64)), strict=False)
        try:
            return reader.getNumPages()
        except Exception:
            try:
                return len(reader.pages)
            except Exception:
                return 1

    def _bo_hiring_offer_pdf_content(self):
        """Render the Destiny offer letter as PDF bytes (UTF-8 safe)."""
        self.ensure_one()
        report = self.env.ref(
            'bo_hiring_automation.action_report_bo_hiring_offer_letter',
            raise_if_not_found=False,
        )
        if report:
            pdf_content, _fmt = report._render_qweb_pdf(
                report.report_name,
                res_ids=self.ids,
            )
            if pdf_content:
                return pdf_content
        # Fallback: single HTML document with explicit UTF-8 charset for wkhtmltopdf.
        html = self._bo_hiring_fix_utf8_mojibake(str(self._bo_hiring_render_offer_html()))
        body = (
            '<!DOCTYPE html><html><head>'
            '<meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>'
            '<meta charset="utf-8"/>'
            '<style>body{margin:0;padding:24px;font-family:DejaVu Sans,Arial,Helvetica,sans-serif;}'
            '@page{size:A4;margin:12mm;}</style></head><body>'
            + html
            + '</body></html>'
        )
        pdf_content = self.env['ir.actions.report']._run_wkhtmltopdf([body])
        if not pdf_content:
            raise UserError(_('Could not generate the offer letter PDF.'))
        return pdf_content

    def _bo_hiring_create_offer_sign_template_from_letter(self):
        """Build the Destiny offer Sign template (PDF letter + signature field)."""
        self.ensure_one()
        if 'sign.template' not in self.env:
            raise UserError(_(
                'The Sign module is not installed. '
                'Install it to send the offer for signature.'
            ))
        pdf_content = self._bo_hiring_offer_pdf_content()
        filename = _('Offer - %s.pdf') % (
            self.partner_name or self.display_name or self.id
        )
        datas = base64.b64encode(pdf_content)
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': datas,
            'mimetype': 'application/pdf',
            'res_model': self._name,
            'res_id': self.id,
        })
        template = self.env['sign.template'].create({
            'attachment_id': attachment.id,
        })
        role = (
            self.env.ref('sign.sign_item_role_employee', raise_if_not_found=False)
            or self.env.ref('sign.sign_item_role_default')
        )
        signature_type = self.env.ref('sign.sign_item_type_signature')
        # Always page 1 under «Firma candidato:» (.o_bo_hiring_offer_signature).
        # posY lower than before so the field stays on the first page.
        self.env['sign.item'].create({
            'template_id': template.id,
            'type_id': signature_type.id,
            'responsible_id': role.id,
            'page': 1,
            'posX': 0.08,
            'posY': 0.78,
            'width': 0.38,
            'height': 0.07,
            'name': ' ',
        })
        return template

    def _bo_hiring_offer_sign_url(self):
        """Public Sign URL for the applicant to sign the offer."""
        self.ensure_one()
        sign_request = self.bo_hiring_offer_sign_request_id
        if not sign_request or sign_request.state in ('canceled', 'signed'):
            return False
        partner = self.partner_id
        items = sign_request.request_item_ids.filtered(
            lambda item: item.partner_id == partner
        )
        item = items[:1] or sign_request.request_item_ids[:1]
        if not item:
            return False
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        ).rstrip('/')
        return '%s/sign/document/%s/%s' % (
            base_url,
            sign_request.id,
            item.sudo().access_token,
        )

    def _bo_hiring_send_offer_sign_mail(self):
        """Send the general offer-sign invitation mail (link only, no letter HTML)."""
        self.ensure_one()
        email = self.email_from or (self.partner_id.email if self.partner_id else False)
        if not email:
            raise UserError(_('The applicant needs an email address.'))
        if not self._bo_hiring_offer_sign_url():
            raise UserError(_('The offer Sign request has no signing link.'))
        template = self._bo_hiring_mail_template(
            'bo_hiring_automation.offer_sign_mail_template_id',
            'bo_hiring_automation.mail_template_applicant_offer_sign',
        )
        if not template:
            raise UserError(_('Configure the offer signature email template.'))
        self._bo_hiring_post_applicant_mail(template)
        return True

    def _bo_hiring_prepare_offer_with_template(self, template, signer=None):
        """Create the offer Sign request and email the signing link.

        If ``template`` is empty, builds the Destiny offer letter Sign template
        (PDF + signature field). If a Sign template is selected, that document
        is used instead. The letter HTML is kept as an internal preview only;
        the applicant email is a short invitation with the Sign link.
        """
        if not self.env.context.get('bo_hiring_auto_offer'):
            if not self.env.user.has_group(GROUP_MANAGER):
                raise UserError(_(
                    'Only a Hiring Automation administrator can prepare the offer.'
                ))
        self._bo_hiring_assert_survey_done()
        self._bo_hiring_assert_offer_ready()
        selected_template = template.exists() if template else self.env['sign.template']
        for applicant in self:
            if not applicant.partner_id:
                raise UserError(_('Create the applicant contact before the offer.'))
            offer_signer = signer or (
                applicant._bo_hiring_offer_user()
                if self.env.context.get('bo_hiring_auto_offer')
                else self.env.user
            )
            if not offer_signer or not offer_signer.partner_id:
                raise UserError(_(
                    'The applicant is suitable, but no Hiring Automation '
                    'administrator was found to prepare the offer.'
                ))
            # Preview for HR only; never include this HTML in the email body.
            applicant.bo_hiring_offer_body = applicant._bo_hiring_render_offer_html()
            used_destiny_letter = not selected_template
            offer_template = selected_template
            if used_destiny_letter:
                offer_template = applicant._bo_hiring_create_offer_sign_template_from_letter()
            roles = offer_template.sign_item_ids.responsible_id
            if not roles:
                raise UserError(_(
                    'The Sign template "%s" has no signer role.'
                ) % offer_template.display_name)
            request_items = []
            for index, role in enumerate(roles):
                partner = applicant.partner_id if index == 0 else offer_signer.partner_id
                request_items.append(Command.create({
                    'partner_id': partner.id,
                    'role_id': role.id,
                }))
            reference = _('Offer %s') % (applicant.partner_name or applicant.display_name)
            sign_request = self.env['sign.request'].create({
                'template_id': offer_template.id,
                'reference': reference,
                'subject': _('Job offer — %s') % (
                    applicant.job_id.name or applicant.display_name
                ),
                # Keep Sign's own mail body empty; we send a dedicated mail.template.
                'message': False,
                'request_item_ids': request_items,
            })
            applicant.write({
                'bo_hiring_offer_prepared': True,
                'bo_hiring_offer_template_id': offer_template.id,
                'bo_hiring_offer_sign_request_id': sign_request.id,
            })
            applicant._bo_hiring_send_offer_sign_mail()
            if used_destiny_letter:
                note = _(
                    'Destiny offer letter Sign template created and invitation sent. '
                    'Sign request: %(request)s.'
                ) % {'request': sign_request.display_name}
            else:
                note = _(
                    'Offer Sign invitation sent with template %(template)s. '
                    'Sign request: %(request)s.'
                ) % {
                    'template': offer_template.display_name,
                    'request': sign_request.display_name,
                }
            applicant.message_post(body=note, subtype_xmlid='mail.mt_note')
        return True

    def action_bo_hiring_background_checklist(self):
        check_hiring_user(self.env)
        for applicant in self:
            applicant.message_post(
                body=_(
                    'Colombia background check (manual). '
                    'Official certificate, no public API: %(url)s. '
                    'Record the result in Background Check.'
                ) % {'url': PROCURADURIA_URL},
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_bo_hiring_send_onboarding(self):
        """Open the onboarding wizard (meeting + package)."""
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_(
                'Only a Hiring Automation administrator can send the onboarding pack.'
            ))
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send Onboarding'),
            'res_model': 'bo.hiring.send.onboarding.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_applicant_id': self.id,
                'default_package_id': self.bo_hiring_onboarding_package_id.id,
                'default_meeting_datetime': (
                    self.bo_hiring_onboarding_meeting_datetime
                    or fields.Datetime.now()
                ),
                'default_meeting_link': self.bo_hiring_onboarding_meeting_link or False,
            },
        }

    def _bo_hiring_format_datetime_es(self, value):
        """Readable datetime for onboarding emails (user timezone)."""
        if not value:
            return ''
        dt_value = fields.Datetime.context_timestamp(
            self, fields.Datetime.to_datetime(value),
        )
        return dt_value.strftime('%d/%m/%Y %H:%M')

    def _bo_hiring_onboarding_sign_url(self, sign_request):
        self.ensure_one()
        if not sign_request:
            return False
        partner = self.partner_id
        items = sign_request.request_item_ids.filtered(
            lambda item: item.partner_id == partner
        )
        item = items[:1] or sign_request.request_item_ids[:1]
        if not item:
            return False
        base_url = self.env['ir.config_parameter'].sudo().get_param(
            'web.base.url', '',
        ).rstrip('/')
        return '%s/sign/document/%s/%s' % (
            base_url,
            sign_request.id,
            item.sudo().access_token,
        )

    def _bo_hiring_create_onboarding_sign_request(self, document):
        """Create a Sign request for one onboarding document marked for signature."""
        self.ensure_one()
        if not self.partner_id:
            raise UserError(_('Create the applicant contact before onboarding Sign.'))
        sign_template = document._bo_hiring_resolve_sign_template()
        if not sign_template:
            raise UserError(_(
                'Could not resolve a Sign template for "%s".'
            ) % document.name)
        roles = sign_template.sign_item_ids.responsible_id
        if not roles:
            raise UserError(_(
                'The Sign template for "%s" has no signer role.'
            ) % document.name)
        role = roles[:1]
        sign_request = self.env['sign.request'].create({
            'template_id': sign_template.id,
            'reference': _('Onboarding %s — %s') % (
                document.name,
                self.partner_name or self.display_name,
            ),
            'subject': _('Onboarding document — %s') % (document.name or ''),
            'message': False,
            'request_item_ids': [Command.create({
                'partner_id': self.partner_id.id,
                'role_id': role.id,
            })],
        })
        return sign_request

    def _bo_hiring_send_onboarding_pack(self, package, meeting_datetime, meeting_link):
        """Send the selected onboarding package with meeting details and Sign docs."""
        if not self.env.user.has_group(GROUP_MANAGER):
            raise UserError(_(
                'Only a Hiring Automation administrator can send the onboarding pack.'
            ))
        for applicant in self:
            if not package:
                raise UserError(_('Select an onboarding package.'))
            documents = package._documents_for_send()
            if not documents:
                raise UserError(_(
                    'Onboarding package "%s" has no active documents.'
                ) % package.display_name)

            applicant.write({
                'bo_hiring_onboarding_package_id': package.id,
                'bo_hiring_onboarding_meeting_datetime': meeting_datetime,
                'bo_hiring_onboarding_meeting_link': meeting_link,
            })

            sign_rows = []
            for document in documents.filtered('requires_signature'):
                sign_request = applicant._bo_hiring_create_onboarding_sign_request(
                    document,
                )
                sign_url = applicant._bo_hiring_onboarding_sign_url(sign_request)
                sign_rows.append((document, sign_url))

            meeting_when = applicant._bo_hiring_format_datetime_es(meeting_datetime)
            list_items = []
            for document in documents:
                extra = document.url or ''
                if document.requires_signature:
                    matched = next(
                        (url for doc, url in sign_rows if doc == document),
                        False,
                    )
                    if matched:
                        extra = matched
                list_items.append(
                    Markup('<li><b>%s</b> (%s)%s</li>') % (
                        escape(document.name or ''),
                        escape(
                            _('for signature')
                            if document.requires_signature
                            else (document.document_type or '')
                        ),
                        Markup(' — <a href="%s">%s</a>') % (
                            escape(extra), escape(extra),
                        ) if extra else '',
                    )
                )

            applicant.bo_hiring_onboarding_html = Markup(
                '<p><b>%(meeting_label)s</b>: %(when)s</p>'
                '<p><b>%(link_label)s</b>: <a href="%(link)s">%(link)s</a></p>'
                '<p><b>%(pack_label)s</b>: %(pack)s</p>'
                '<ul>%(items)s</ul>'
            ) % {
                'meeting_label': escape(_('Onboarding meeting')),
                'when': escape(meeting_when),
                'link_label': escape(_('Meeting link')),
                'link': escape(meeting_link or ''),
                'pack_label': escape(_('Package')),
                'pack': escape(package.display_name),
                'items': Markup('').join(list_items),
            }

            template = applicant._bo_hiring_mail_template(
                'bo_hiring_automation.applicant_onboarding_mail_template_id',
                'bo_hiring_automation.mail_template_applicant_onboarding',
            )
            if not template:
                raise UserError(_('Configure the applicant onboarding template.'))
            applicant._bo_hiring_post_applicant_mail(
                template,
                attachment_ids=documents._bo_hiring_attachment_copies().ids,
            )
            applicant.message_post(
                body=_(
                    'Onboarding package "%(pack)s" sent with meeting on %(when)s.'
                ) % {
                    'pack': package.display_name,
                    'when': meeting_when,
                },
                subtype_xmlid='mail.mt_note',
            )
        return True
