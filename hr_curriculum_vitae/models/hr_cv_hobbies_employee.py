
from odoo import fields, models


class HRCVHobbiesEmployee(models.Model):
    """This Class is used to define fields
    and methods for HR CV Hobbies Employee."""

    _name = "hr.cv.hobbies.employee"
    _description = "HR CV Hobbies Employee"

    hobby_id = fields.Many2one('hr.hobbies')
    employee_id = fields.Many2one('hr.employee')
    hr_cv_employee_id = fields.Many2one('hr.cv.employee')
    active = fields.Boolean(default=True)
    description = fields.Text()
