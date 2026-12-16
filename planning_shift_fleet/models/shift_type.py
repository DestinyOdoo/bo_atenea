from odoo import models, fields, api
from odoo.exceptions import UserError

class ShiftType(models.Model):
    _name = 'shift.type'
    _description = 'Shift Type'

    name = fields.Char(string='Reference', required=True)
    description = fields.Text(string='Description', required=True)
