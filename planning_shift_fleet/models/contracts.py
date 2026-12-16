from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import timedelta


class ContractSection(models.Model):
    _name = 'contracts.section'
    _description = 'Contract Section'
    _order = 'sequence desc'

    sequence = fields.Char(string='Sequence', required=True, readonly=True, default='New')
    contact = fields.Many2one('res.partner', string='Contact', required=True, domain=[('driver', '=', True)])
    date = fields.Date(string='Start Date', required=True)
    quotas = fields.Integer(string='Number of installments', required=True)
    status = fields.Selection([
        ('New', 'New'),
        ('In Process', 'In Process'),
        ('Finalized', 'Finalized'),
    ], string='Status', default='New', required=True)
    weekly_fee = fields.Float(string='Weekly Fee', required=True)
    reason_termination = fields.Text(string='Reason for Termination')
    payment_ids = fields.One2many('contracts.payment', 'contract_id', string='Payments')
    

    @api.model
    def create(self, vals):
        if vals.get('sequence', 'New') == 'New':
            vals['sequence'] = self.env['ir.sequence'].next_by_code('contract.section.sequence') or 'New'
        return super().create(vals)

    def action_start_process(self):
        for rec in self:
            if rec.status != 'New':
                raise UserError("Contract is not in 'New' status.")
            rec.status = 'In Process'

    def action_finalize_contract(self):
        for rec in self:
            if rec.status != 'In Process':
                raise UserError("Only 'In Process' contracts can be finalized.")
            rec.status = 'Finalized'

    def action_reset_to_new(self):
        for rec in self:
            if rec.status != 'In Process':
                raise UserError("The contract has already been finalized.")
            rec.status = 'New'

    def generate_weekly_payments(self):
        for rec in self:
            if not rec.date or not rec.quotas or not rec.contact or not rec.weekly_fee:
                raise UserError("Ensure all required fields are filled.")
            existing_payments = self.env['contracts.payment'].search([('contract_id', '=', rec.id)])
            if existing_payments:
                raise UserError("This contract already has generated payments.")
            total_weeks = rec.quotas
            for i in range(total_weeks):
                payment_date = rec.date + timedelta(weeks=i)
                self.env['contracts.payment'].create({
                    'contract_id': rec.id,
                    'contact': rec.contact.id,
                    'date': payment_date,
                    'amount': rec.weekly_fee,
                    'status': 'Unpaid',
                    'payment_sequence': f"{rec.sequence}-{i + 1}",
                })
