
from odoo import fields, models


class HRCVHoldingEmployee(models.Model):
    """This Class is used to define fields and
    methods for HR CV Holding Employee."""

    _name = "hr.cv.holding.employee"
    _description = "HR CV Holding Employee"
    _rec_name = 'holding_id'

    holding_id = fields.Many2one('hr.holding')
    employee_id = fields.Many2one('hr.employee')
    hr_cv_employee_id = fields.Many2one('hr.cv.employee')
    active = fields.Boolean(default=True)
    description = fields.Text()
