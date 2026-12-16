
from odoo import fields, models


class HRExperienceArea(models.Model):
    """This Class is used to define fields
    and methods for HR Experience Area."""

    _name = "hr.experience.area"
    _description = "HR Experience Area"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
