
from odoo import fields, models


class HrCostLine(models.Model):
    """HrCostLine."""

    _name = 'hr.cost.line'
    _description = 'Hr Cost Line'

    name = fields.Char()
    name_interface = fields.Char()
    code = fields.Char()
    description = fields.Text()
