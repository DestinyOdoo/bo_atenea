
from odoo import fields, models


class HRAcademicLevel(models.Model):
    """This Class is used to define fields
    and methods for HR Academic Level."""

    _name = "hr.academic.level"
    _description = "HR Academic Level"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
