
from odoo import fields, models


class AccountJournal(models.Model):
    """Added payroll boolean in journal."""

    _inherit = "account.journal"

    is_payroll = fields.Boolean('Payroll')
