from odoo import models, fields

class HrContractCompletion(models.Model):
    _name = 'hr.contract.completion'
    _description = 'Contract Completion'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    completion_date = fields.Date(string='Completion Date', required=True)
    status = fields.Selection([('completed', 'Completed'), ('pending', 'Pending')], default='pending')