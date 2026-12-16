
from odoo import fields, models


class HrCotractType(models.Model):
    """HrCotractType."""

    _name = 'hr.cotract.type'
    _description = 'Hr Cotract Type'

    name = fields.Char()
    description = fields.Text()
