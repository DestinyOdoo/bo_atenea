
from odoo import fields, models


class HrEmployeeUnity(models.Model):
    """HrEmployeeUnity."""

    _name = 'hr.employee.unity'
    _description = 'Hr Employee Unity'

    name = fields.Char()
    code = fields.Char()
    description = fields.Text()
