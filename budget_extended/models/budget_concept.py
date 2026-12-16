from odoo import api, fields, models, _

class BudgetConcept(models.Model):
    _name = 'budget.concept'
    _description = 'Budget Concept'
    _rec_name = 'name'

    name = fields.Char()
    description = fields.Text()
    accounting_nature = fields.Selection([('positive', 'Positive'),('negative', 'Negative')], string="Accounting Nature")
    account_ids = fields.Many2many("account.account", string="Journals")
