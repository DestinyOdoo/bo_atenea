
from odoo import fields, models


class HRAcademicArea(models.Model):
    """This Class is used to define fields and methods for HR Experience Area."""

    _name = "hr.academic.area"
    _description = "HR Academic Area"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
