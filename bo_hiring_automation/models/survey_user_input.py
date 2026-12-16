# -*- coding: utf-8 -*-

import logging

from odoo import _, api, models, SUPERUSER_ID
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SurveyUserInput(models.Model):
    _inherit = 'survey.user_input'

    def _mark_done(self):
        result = super()._mark_done()
        # Run hiring review after this request commits. Doing it in the same
        # transaction flushes survey.user_input again (survey_done compute /
        # search) and can raise SerializationFailure on concurrent update.
        self._bo_hiring_schedule_completed_survey_review()
        return result

    def _bo_hiring_schedule_completed_survey_review(self):
        input_ids = list(self.ids)
        if not input_ids:
            return
        registry = self.env.registry
        context = dict(self.env.context)

        def _review_after_commit():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, SUPERUSER_ID, context)
                    env['survey.user_input'].browse(input_ids)._bo_hiring_review_completed_survey()
                    cr.commit()
            except Exception:
                _logger.exception(
                    'Deferred hiring survey review failed for inputs %s',
                    input_ids,
                )

        self.env.cr.postcommit.add(_review_after_commit)

    def _bo_hiring_matching_applicants(self):
        self.ensure_one()
        Applicant = self.env['hr.applicant'].sudo()
        linked = Applicant.search([
            ('bo_hiring_survey_user_input_id', '=', self.id),
        ])
        if linked:
            return linked
        if not self.survey_id:
            return Applicant.browse()
        domain = [('job_id.bo_hiring_survey_id', '=', self.survey_id.id)]
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        elif self.email:
            domain.append(('email_from', '=', self.email))
        else:
            return Applicant.browse()
        return Applicant.search(domain)

    def _bo_hiring_review_completed_survey(self):
        """Review a finished mandatory survey and prepare the offer when suitable."""
        for user_input in self.filtered(lambda item: item.state == 'done'):
            for applicant in user_input._bo_hiring_matching_applicants():
                if applicant.bo_hiring_survey_user_input_id != user_input:
                    applicant.bo_hiring_survey_user_input_id = user_input.id
                applicant._bo_hiring_review_finished_survey(user_input=user_input)


class HrApplicantSurvey(models.Model):
    _inherit = 'hr.applicant'

    def _bo_hiring_review_finished_survey(self, user_input=None):
        self.ensure_one()
        # Next funnel step after the mandatory survey: Oferta (regardless of
        # AI suitability; that only gates preparing/sending the letter).
        self._bo_hiring_move_to_offer()
        try:
            self.with_context(
                bo_hiring_skip_group_check=True,
                bo_hiring_survey_just_done=True,
                bo_hiring_finished_user_input_id=user_input.id if user_input else False,
            ).action_bo_hiring_survey_report()
        except (UserError, ValueError) as error:
            self.message_post(
                body=_(
                    'The survey was completed, but the review could not be created: %s'
                ) % error,
                subtype_xmlid='mail.mt_note',
            )
            return
        except Exception:
            _logger.exception(
                'Hiring survey review failed for applicant %s', self.id,
            )
            self.message_post(
                body=_('The survey was completed, but the review could not be created.'),
                subtype_xmlid='mail.mt_note',
            )
            return
        if self.bo_hiring_survey_suitable != 'suitable':
            self.message_post(
                body=_(
                    'The Tendisk analyst did not mark the applicant as suitable '
                    'for the job. The offer was not sent.'
                ),
                subtype_xmlid='mail.mt_note',
            )
            return
        if self.bo_hiring_offer_prepared:
            return
        try:
            self._bo_hiring_auto_prepare_offer()
        except (UserError, ValueError) as error:
            self.message_post(
                body=_(
                    'The applicant is suitable, but the offer could not be prepared: %s'
                ) % error,
                subtype_xmlid='mail.mt_note',
            )
        except Exception:
            _logger.exception(
                'Hiring offer failed for applicant %s', self.id,
            )
            self.message_post(
                body=_('The applicant is suitable, but the offer could not be prepared.'),
                subtype_xmlid='mail.mt_note',
            )
