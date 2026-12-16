
from odoo import fields, models


class ReasonDisqualification(models.Model):
    """This Class is used to define fields and
    methods for Reason Disqualification."""

    _name = "reason.disqualification"
    _description = "Reason Disqualification"

    name = fields.Char('Name')
    description = fields.Text('Description')
