
from odoo import fields, models


class HrPayrollConfigParameters(models.Model):
    """Hr Payroll Config Parameters."""

    _name = "hr.payroll.config.parameters"
    _description = "Hr Payroll Config Parameters"

    name = fields.Char()
