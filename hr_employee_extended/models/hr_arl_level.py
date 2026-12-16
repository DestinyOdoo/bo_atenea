
from odoo import fields, models


class HrArlLevel(models.Model):
    """HrArlLevel."""

    _name = 'hr.arl.level'
    _description = 'Hr Arl Level'

    name = fields.Char()
    code = fields.Char()
    description = fields.Text()
