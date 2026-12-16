from odoo import models, fields,api

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    survey_feedback_reminder = fields.Integer(
        string='Survey Feedback Reminder',
        help='Number of days to send a reminder for survey feedback',
        config_parameter='des_survey_reminder.survey_feedback_reminder'
    )
