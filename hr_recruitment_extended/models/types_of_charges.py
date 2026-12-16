
from odoo import fields, models, api, _


class TypesOfCharges(models.Model):
    """Different Types Of Charges."""

    _name = "types.of.charges"
    _description = "Types Of Charges"

    name = fields.Char()
    nivel = fields.Char()
