
from odoo import fields, models


class HRSports(models.Model):
    """This Class is used to define fields and methods for HR Sports."""

    _name = "hr.sports"
    _description = "HR Sports"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
