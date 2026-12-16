# -*- coding: utf-8 -*-

from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    cost_expense_type = fields.Selection(
        selection=[
            ('cost', 'Cost'),
            ('expense', 'Expense'),
            ('income', 'Income'),
        ],
        string='Cost / Expense',
        help='Classify this financial account as Cost, Expense or Income for '
             'analytic project reports.',
    )
