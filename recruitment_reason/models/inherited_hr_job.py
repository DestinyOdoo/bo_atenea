
from odoo import fields, models


class HrJob(models.Model):
    _inherit = "hr.job"

    recruitment_reason_id = fields.Many2one('recruitment.reason',
                                            'Recruitment Reasons')
    salary = fields.Float()
    experience = fields.Text()
    observation = fields.Text()
    lang_id = fields.Many2one('res.lang', string="Language")
