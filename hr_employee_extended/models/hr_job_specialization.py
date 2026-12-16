
from odoo import api, fields, models


class HRJobSpecialization(models.Model):

    _name = "hr.job.specialization"
    _description = "HR Job Specialization"

    name = fields.Char('Name')
    code = fields.Char('Code')
    job_id = fields.Many2one('hr.job', 'Job Position')
