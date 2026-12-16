from odoo import models, fields


class HrMaritalStatus(models.Model):
    _name = 'hr.marital.status'
    _description = 'Marital Status'

    name = fields.Char('Name', required=True)
