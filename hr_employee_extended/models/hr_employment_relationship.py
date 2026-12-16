
from odoo import fields, models


class HrEmploymentRelationship(models.Model):
    """HrEmploymentRelationship."""

    _name = 'hr.employment.relationship'
    _description = 'Hr Employment Relationship'

    name = fields.Char()
    code = fields.Char()
    description = fields.Text()
