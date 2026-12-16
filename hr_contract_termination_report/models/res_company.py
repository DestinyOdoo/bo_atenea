
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    payroll_director_id = fields.Many2one(
        'res.partner', 'Payroll Director')
