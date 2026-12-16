# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from werkzeug.urls import url_join


class SurveyGenerateWizard(models.TransientModel):
    _name = 'survey.generate.wizard'
    _description = 'Generate Survey for Contact'

    survey_id = fields.Many2one(
        'survey.survey',
        string='Survey',
        required=True,
        readonly=True
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Contact',
        required=True
    )

    def action_confirm(self):
        self.ensure_one()
        survey = self.survey_id
        partner = self.partner_id

        survey.check_validity()

        # Create answer with test_entry=False (real attempt)
        user_input = survey._create_answer(
            user=self.env.user,
            partner=partner,
            test_entry=False,
        )

        # Create partner.survey.send line (assign to contact)
        self.env['partner.survey.send'].create({
            'partner_id': partner.id,
            'survey_user_input_id': user_input.id,
            'state': 'pending',
        })

        # Open survey in browser (same flow as Test Survey but with answer_token)
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        survey_url = url_join(
            base_url,
            '/survey/start/%s?answer_token=%s' % (survey.access_token, user_input.access_token)
        )

        return {
            'type': 'ir.actions.act_url',
            'name': _('Take Survey'),
            'target': 'new',
            'url': survey_url,
        }
