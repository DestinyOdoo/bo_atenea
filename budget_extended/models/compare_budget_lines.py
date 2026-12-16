from odoo import api, fields, models, _

class CompareBudgetLines(models.Model):
    _name = 'compare.budget.lines'
    _description = 'Compare Budget Lines'


    general_budget_id = fields.Many2one('account.budget.post', string='General Budget')
    analytic_account_id = fields.Many2one('account.analytic.account', string='Analytic Account')
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    planned_amount = fields.Float(string='Planned Amount')
    practical_amount = fields.Float(string='Practical Amount')
    theoritical_amount = fields.Float(string='Theoretical Amount')
    currency_id = fields.Many2one('res.currency', string='Currency')
    is_above_budget = fields.Boolean(string='Above Budget')
