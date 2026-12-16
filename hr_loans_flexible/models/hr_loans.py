from odoo import models, fields, api
from datetime import timedelta, date
from dateutil.relativedelta import relativedelta

class HrLoan(models.Model):
    _name = 'hr.loan'
    _description = 'HR Loan'

    name = fields.Char(string="Loan Reference", required=True, copy=False, readonly=True, default='New')
    borrower_id = fields.Many2one('res.partner', string="Borrower", required=True)
    total_amount = fields.Float(string="Total Amount", required=True)
    interest_rate = fields.Float(string="Interest Rate (%)")
    number_of_periods = fields.Integer(string="Number of Periods", required=True)
    payment_periodicity = fields.Selection([
        ('weekly', 'Weekly'),
        ('biweekly', 'Bi-weekly'),
        ('monthly', 'Monthly'),
    ], string="Payment Periodicity", required=True)
    first_payment_date = fields.Date(string="First Payment Date", required=True)
    line_ids = fields.One2many('hr.loan.line', 'loan_id', string="Payment Lines", compute="_compute_lineas_loan", store=True)

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('hr.loan') or 'New'
        return super(HrLoan, self).create(vals)

    @api.depends('total_amount', 'interest_rate', 'number_of_periods', 'payment_periodicity', 'first_payment_date')
    def _compute_lineas_loan(self):
        for loan in self:
            loan.line_ids.unlink()
            if not all([loan.total_amount, loan.number_of_periods, loan.payment_periodicity, loan.first_payment_date]):
                continue

            # Calculate time in years
            if loan.payment_periodicity == 'weekly':
                time_years = loan.number_of_periods / 52
            elif loan.payment_periodicity == 'biweekly':
                time_years = loan.number_of_periods / 26
            else:  # monthly
                time_years = loan.number_of_periods / 12

            # Simple Interest Calculation
            interest = (loan.total_amount * loan.interest_rate * time_years) / 100
            total_payable = loan.total_amount + interest
            amount_per_period = total_payable / loan.number_of_periods

            payment_date = loan.first_payment_date
            lines = []

            for i in range(loan.number_of_periods):
                lines.append((0, 0, {
                    'date': payment_date,
                    'amount': round(amount_per_period, 2),
                }))

                if loan.payment_periodicity == 'weekly':
                    payment_date += timedelta(weeks=1)
                elif loan.payment_periodicity == 'biweekly':
                    payment_date += timedelta(weeks=2)
                elif loan.payment_periodicity == 'monthly':
                    payment_date += relativedelta(months=1)

            loan.line_ids = lines


class HrLoanLine(models.Model):
    _name = 'hr.loan.line'
    _description = 'Loan Payment Line'

    loan_id = fields.Many2one('hr.loan', string="Loan Reference", ondelete='cascade')
    date = fields.Date(string="Payment Date", required=True)
    amount = fields.Float(string="Amount", required=True)
