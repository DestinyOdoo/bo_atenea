
from odoo import fields, models


class HRCVPersonalEmployeeType(models.Model):
    """This Class is used to define fields and methods
     for HR CV Personal Employee Type."""

    _name = "hr.cv.personal.employee.type"
    _description = "HR CV Personal Employee Type"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
