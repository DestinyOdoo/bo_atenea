# -*- coding: utf-8 -*-

from odoo import models, _


class SurveySurvey(models.Model):
    _inherit = 'survey.survey'

    def action_generate_survey(self):
        """Open wizard to select contact, then create answer (test_entry=False) and open survey."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generate Survey for Contact'),
            'res_model': 'survey.generate.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_survey_id': self.id,
            },
        }
