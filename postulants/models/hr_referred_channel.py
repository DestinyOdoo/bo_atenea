
from odoo import fields, models


class HRReferredChannel(models.Model):
    """This Class is used to define fields
    and methods for HR Referred Channel."""

    _name = "hr.referred.channel"
    _description = "HR Referred Channel"

    name = fields.Char()
    description = fields.Text()
