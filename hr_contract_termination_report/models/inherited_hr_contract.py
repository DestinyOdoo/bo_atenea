
from odoo import fields, models


class HrContract(models.Model):
    _inherit = "hr.contract"

    contract_type = fields.Selection([
        ('fixed', 'definido'),
        ('indefinite', 'indefinido')], default='fixed')
