
from odoo import fields, models


class HRCategoryHobbies(models.Model):
    """This Class is used to define fields
    and methods for HR Category Hobbies."""

    _name = "hr.category.hobbies"
    _description = "HR Category Hobbies"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
