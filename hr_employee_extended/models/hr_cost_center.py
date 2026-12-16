
from odoo import fields, models


class HrCostCenter(models.Model):
    """HrCostCenter."""

    _name = 'hr.cost.center'
    _description = 'Hr Cost Center'

    name = fields.Char()
    name_interface = fields.Char()
    code = fields.Char()
    description = fields.Text()
