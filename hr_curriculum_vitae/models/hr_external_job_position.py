
from odoo import fields, models


class HRExternalJobPosition(models.Model):
    """This Class is used to define fields
    and methods for HR External Job Position."""

    _name = "hr.external.job.position"
    _description = "HR External Job Position"

    name = fields.Char()
    description = fields.Text()
    active = fields.Boolean(default=True)
