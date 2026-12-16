from odoo import models, fields


class CustomerDebit(models.Model):
    """
    New model to manage debits given to customer.
    """
    _name = 'customer.debit'
    _description = 'Customer Debit Records'

    name = fields.Char(string='Name', required=True, copy=False,
        help="Name or reference of the Debit record")
    debit_amount = fields.Monetary(string='Debit Amount', default=0.0,
        help="Amount to be debited from the customer")
    credit_amount = fields.Monetary(string='Credit Amount', default=0.0,
        currency_field='currency_id', help="Amount to be credited to the customer")
    company_id = fields.Many2one('res.company', string='Company',
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Customer')
