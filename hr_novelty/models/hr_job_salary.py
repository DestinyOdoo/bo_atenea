

from odoo import api, fields, models


class HrJobSalary(models.Model):
    """Hr Job Salary."""

    _name = 'hr.job.salary'
    _description = 'Hr Job Salary'

    job_id = fields.Many2one('hr.job', 'Job')
    name = fields.Char()
    value = fields.Float()


    def name_get(self):
        result = []
        for rec in self:
            name = '%s - %s' % (rec.name, rec.value)
            result.append((rec.id, name))
        return result
