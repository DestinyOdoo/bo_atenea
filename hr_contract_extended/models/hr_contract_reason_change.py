from odoo import models, fields


class HrContractReasonChange(models.Model):
    _name = 'hr.contract.reason.change'
    _description = 'Contract Reason Change'

    name = fields.Char('Name', required=True)
    description = fields.Text('Description')
