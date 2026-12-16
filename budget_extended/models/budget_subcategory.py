from odoo import api, fields, models, _

class BudgetSubcategory(models.Model):
    _name = 'budget.subcategory'
    _description = 'Budget Subcategory'
    _rec_name = 'name'

    name = fields.Char()
    description = fields.Text()
    category_id = fields.Many2one('budget.category', string="Category")
