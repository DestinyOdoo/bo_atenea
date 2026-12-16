
from odoo import fields, models


class FunctionExecuted(models.Model):
    """This Class is used to define fields and methods for Function Executed."""

    _name = "function.executed"
    _description = "Function Executed"

    name = fields.Char()
    description = fields.Text()
