from odoo import models, fields, api
from dateutil.relativedelta import relativedelta
from werkzeug.urls import url_join


class SurveySurvey(models.Model):
    _inherit = 'survey.survey'

    partner_ids = fields.Many2many(
        'res.partner',
        string='Recipients',
        domain=[('enable_survey_feedback', '=', True)],
        help='Partners who should receive this survey'
    )