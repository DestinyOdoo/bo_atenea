# -*- coding: utf-8 -*-

from odoo import api, fields, models, _


class CfPaymentPlanLineBankAllocation(models.Model):
    """Allocation of a payment to a bank account (from execute wizard)."""

    _name = "cf.payment.plan.line.bank.allocation"
    _description = "Cash Flow Payment Line Bank Allocation"
    _order = "payment_line_id, bank_account_id"

    payment_line_id = fields.Many2one(
        comodel_name="cf.payment.plan.line",
        string="Payment line",
        required=True,
        ondelete="cascade",
    )
    week_id = fields.Many2one(
        comodel_name="cf.payment.plan.week",
        related="payment_line_id.week_id",
        string="Week",
        store=True,
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank account",
        required=True,
    )
    amount = fields.Monetary(
        string="Amount",
        required=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="payment_line_id.currency_id",
        string="Currency",
    )
