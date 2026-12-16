from odoo import models, fields, api

class PaymentProjection(models.Model):
    _name = 'payment.projection'
    _description = 'Payment Projection'

    name = fields.Char(string='Name', required=True, default=lambda self: self.env['ir.sequence'].next_by_code('payment.projection'))
    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Confirmed')], default='draft')
    projection_line_ids = fields.One2many('payment.projection.line', 'projection_id', string='Lines')

class PaymentProjectionLine(models.Model):
    _name = 'payment.projection.line'
    _description = 'Payment Projection Line'

    projection_id = fields.Many2one('payment.projection', ondelete='cascade', required=True)
    employee_id = fields.Many2one('hr.employee', required=True)
    concept = fields.Selection([
        ('net_salary', 'Net Salary'),
        ('bonus', 'Bonus'),
        ('severance', 'Severance'),
        ('severance_interest', 'Severance Interest'),
        ('social_security', 'Social Security'),
        ('vacation_cash', 'Vacation Paid in Cash'),
        ('advance', 'Payroll Advance')
    ], required=True)
    calculation_type = fields.Selection([
        ('manual', 'Manual'),
        ('percentage', 'Percentage'),
        ('fixed', 'Fixed')
    ], default='fixed')
    amount = fields.Float(compute='_compute_amount', store=True)
    notes = fields.Text()

    @api.depends('concept', 'employee_id')
    def _compute_amount(self):
        for line in self:
            contract = line.employee_id.contract_id
            wage = contract.wage if contract else 0.0
            if line.concept == 'net_salary':
                line.amount = wage
            elif line.concept == 'bonus':
                line.amount = 1000.0
            elif line.concept == 'severance':
                line.amount = wage * 0.0833
            elif line.concept == 'severance_interest':
                line.amount = wage * 0.01
            elif line.concept == 'social_security':
                line.amount = wage * 0.28
            else:
                line.amount = 0.0
