
from odoo import fields, models


class HRAcademicInstitution(models.Model):
    """This Class is used to define fields
    and methods for HR Academic Institution."""

    _name = "hr.academic.institution"
    _description = "HR Academic Institution"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
