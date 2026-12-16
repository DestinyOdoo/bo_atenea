from odoo import models, fields, api
from odoo.exceptions import UserError


class ContractPayment(models.Model):
    _name = 'contracts.payment'
    _description = 'Contract Payment'
    _order = 'date'

    contract_id = fields.Many2one('contracts.section', string='Contract', required=True, ondelete='cascade')
    contact = fields.Many2one('res.partner', string='Contact', required=True)
    date = fields.Date(string='Date', required=True)
    amount = fields.Float(string='Amount', required=True)
    status = fields.Selection([
        ('Unpaid', 'Unpaid'),
        ('Paid', 'Paid')
    ], string='Status', default='Unpaid', required=True)

    bank_id = fields.Many2one('res.bank', string='Bank', help='Select the bank used for this payment')
    payment_receipt = fields.Binary(string="Payment Receipt")
    receipt_filename = fields.Char(string="Receipt Filename")
    payment_sequence = fields.Char(string='Payment Sequence', readonly=True)
    contract_status = fields.Selection(related='contract_id.status', store=True)
    readonly_receipt = fields.Boolean(string="Readonly Receipt", compute="_compute_readonly_receipt", store=False)

    @api.depends('status')
    def _compute_readonly_receipt(self):
        for rec in self:
            rec.readonly_receipt = rec.status == 'Paid'

    can_mark_paid = fields.Boolean(
        string='Can Mark as Paid',
        compute='_compute_can_mark_paid',
        store=False
    )

    @api.depends('status')
    def _compute_can_mark_paid(self):
        for rec in self:
            rec.can_mark_paid = rec.status != 'Paid'

    def mark_as_paid(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'contracts.payment',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'view_id': self.env.ref('planning_shift_fleet.view_mark_payment_form').id,
            'context': {
                'readonly': self.status == 'Paid'
            }
        }

    def confirm_payment(self):
        self.ensure_one()

        if self.status == 'Paid':
            return  # Ya está pagado, no hacer nada

        if self.contract_id.status == 'Finalized':
            raise UserError("The contract has already been finalized.")

        if not self.bank_id:
            raise UserError("You must select a bank before confirming the payment.")

        if not self.payment_receipt:
            raise UserError("Please upload the payment receipt before confirming.")

        self.with_context(from_mark_as_paid=True).write({'status': 'Paid'})

    def write(self, vals):
        for rec in self:
            if rec.status == 'Paid' and 'bank_id' in vals:
                raise UserError("You cannot modify the bank of a paid payment.")

            if 'status' in vals and vals['status'] != rec.status:
                if not self.env.context.get('from_mark_as_paid'):
                    raise UserError("You cannot manually change the payment status. Use the 'Mark as Paid' button.")

        return super().write(vals)

    def unlink(self):
        raise UserError("You cannot delete a generated payment.")
