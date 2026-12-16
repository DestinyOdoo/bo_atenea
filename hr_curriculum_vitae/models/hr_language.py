
from odoo import fields, models


class HRLanguage(models.Model):
    """This Class is used to define fields and methods for HR Language."""

    _name = "hr.language"
    _description = "HR Language"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
