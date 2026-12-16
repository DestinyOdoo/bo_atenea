
from odoo import fields, models


class AnimalType(models.Model):
    """This Class is used to define fields and methods for Animal Type."""

    _name = "animal.type"
    _description = "Animal Type"

    name = fields.Char('Name')
    description = fields.Text('Description')
