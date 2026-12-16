

from odoo import fields, models


class MotivoTalento(models.Model):
    """Add the information of the Motivo Talento."""

    _name = "motivo.talento"
    _description = "Motivo Talento"

    name = fields.Char()
