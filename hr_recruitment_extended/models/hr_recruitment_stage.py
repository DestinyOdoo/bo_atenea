
from odoo import fields, models


class HRRecruitmentStage(models.Model):
    _inherit = "hr.recruitment.stage"

    add_evaluation = fields.Boolean('Add Evaluation?')
