from odoo import models, fields, api


class ResPartner(models.Model):
    _inherit = "res.partner"

    debit_ids = fields.One2many("customer.debit", "partner_id", string="Customer Dedits")
    available_debit_balance = fields.Monetary( string="Available debit Balance",
        help="Total available credit = Total debit - Total credit", store=True,
        compute="_compute_available_debit_balance")

    @api.depends("debit_ids.credit_amount", "debit_ids.debit_amount")
    def _compute_available_debit_balance(self):
        for partner in self:
            partner.available_debit_balance = sum(
                partner.debit_ids.mapped("debit_amount")
            ) - sum(partner.debit_ids.mapped("credit_amount"))
