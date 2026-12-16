

from odoo import fields, models


class HrSalaryStructureType(models.Model):
    """Add the information of the Hr Salary Structure Type."""

    _name = "hr.salary.structure.type"
    _description = "Hr Salary Structure Type"

    name = fields.Char()
