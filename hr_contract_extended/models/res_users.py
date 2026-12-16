from odoo import models, fields


class ResUsers(models.Model):
    _inherit = 'res.users'

    employee_id = fields.Many2one(
        'hr.employee', string='Related Employee', ondelete='restrict', tracking=True)