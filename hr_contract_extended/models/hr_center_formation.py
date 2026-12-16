from odoo import models, fields


class HrCenterFormation(models.Model):
    _name = 'hr.center.formation'
    _description = 'Center Formation'

    name = fields.Char('Name', required=True)
    description = fields.Text('Description')
