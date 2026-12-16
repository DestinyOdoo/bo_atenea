
from odoo import fields, models


class HRReasonChanged(models.Model):
    """This Class is used to define fields
    and methods for HR Reason Changed."""

    _name = "hr.reason.changed"
    _description = "HR Reason Changed"

    name = fields.Char()
    description = fields.Text()
