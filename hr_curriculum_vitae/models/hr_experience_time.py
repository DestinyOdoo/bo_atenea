
from odoo import fields, models


class HRExperienceTime(models.Model):
    """This Class is used to define fields and methods
    for HR Experience Time."""

    _name = "hr.experience.time"
    _description = "HR Experience Time"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
