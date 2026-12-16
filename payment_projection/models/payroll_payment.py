from odoo import models, fields, api

class PayrollPayment(models.Model):
    _name = 'payroll.payment'
    _description = 'Payroll Payment'

    name = fields.Char(default=lambda self: self.env['ir.sequence'].next_by_code('payroll.payment'))
    employee_id = fields.Many2one('hr.employee', required=True)
    payment_date = fields.Date(required=True)
    payment_method = fields.Selection([
        ('bank', 'Bank Transfer'),
        ('cash', 'Cash'),
        ('check', 'Check')
    ], default='bank')
    bank_account_id = fields.Many2one('res.partner.bank')
    payment_line_ids = fields.One2many('payroll.payment.line', 'payment_id')
    total_paid_amount = fields.Float(compute='_compute_total_paid', store=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled')
    ], default='draft')

    @api.depends('payment_line_ids.amount')
    def _compute_total_paid(self):
        for rec in self:
            rec.total_paid_amount = sum(line.amount for line in rec.payment_line_ids)

class PayrollPaymentLine(models.Model):
    _name = 'payroll.payment.line'
    _description = 'Payroll Payment Line'

    payment_id = fields.Many2one('payroll.payment', required=True, ondelete='cascade')
    concept = fields.Char(required=True)
    amount = fields.Float(required=True)
