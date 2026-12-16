# -*- coding: utf-8 -*-

from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    partner_survey_send_ids = fields.One2many(
        'partner.survey.send',
        'partner_id',
        string='Surveys to Send'
    )
    partner_survey_send_count = fields.Integer(
        compute='_compute_partner_survey_send_count',
        string='Surveys Count'
    )

    def _compute_partner_survey_send_count(self):
        for partner in self:
            partner.partner_survey_send_count = len(partner.partner_survey_send_ids)

    def action_view_partner_survey_send(self):
        self.ensure_one()
        return {
            'name': 'Surveys to Send',
            'type': 'ir.actions.act_window',
            'res_model': 'partner.survey.send',
            'view_mode': 'tree,form',
            'domain': [('partner_id', '=', self.id)],
        }
