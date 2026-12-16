from odoo import api, fields, models, _

class BudgetCategory(models.Model):
    _name = 'budget.category'
    _description = 'Budget Category'
    _rec_name = 'name'

    name = fields.Char()
    description = fields.Text()
    concept_id = fields.Many2one('budget.concept', string="Concept")
