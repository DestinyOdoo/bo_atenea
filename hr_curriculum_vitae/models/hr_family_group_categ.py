
from odoo import fields, models


class HRFamilyGroupCategory(models.Model):
    """This Class is used to define fields
    and methods for HR Family Group Category."""

    _name = "hr.family.group.categ"
    _description = "HR Family Group Category"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
