
from odoo import fields, models


class HrYouType(models.Model):
    _name = "hr.you.type"
    _description = "Hr You Type"

    name = fields.Char()
    description = fields.Text()
