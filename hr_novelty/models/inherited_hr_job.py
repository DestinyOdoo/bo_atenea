

from odoo import fields, models


class HrJob(models.Model):
    """Hr Job."""

    _inherit = 'hr.job'

    hr_novelty_job_ids = fields.One2many('hr.novelty.job', 'job_id')
    salaries_ids = fields.One2many('hr.job.salary', 'job_id')
