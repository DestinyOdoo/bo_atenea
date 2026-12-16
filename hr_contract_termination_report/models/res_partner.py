
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    sign_digital = fields.Binary('Sign Digital')
    payroll_director = fields.Boolean('Is Payroll Director')
