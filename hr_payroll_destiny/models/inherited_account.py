
from odoo import fields, models


class Account(models.Model):
    """Added the payroll field in the account."""

    _inherit = "account.account"

    is_payroll = fields.Boolean('Payroll')
