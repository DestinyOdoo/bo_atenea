
from odoo import fields, models


class RecruitmentReasons(models.Model):
    _name = "recruitment.reason"
    _description = 'Recruitment Reason'

    name = fields.Char('Name')
    description = fields.Text('Description')
    abbreviation = fields.Char('Abbreviation')
