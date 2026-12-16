# -*- coding: utf-8 -*-

from odoo import fields, models


class CfExpenseType(models.Model):
    """Expense type for cash flow payment rules (payroll, loan, tax, etc.)."""

    _name = "cf.expense.type"
    _description = "Cash Flow Expense Type"
    _order = "ai_priority, sequence, code"

    name = fields.Char(
        string="Name",
        required=True,
        translate=True,
    )
    code = fields.Char(
        string="Code",
        required=True,
        help="Internal code (e.g. payroll, loan, tax).",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Display order.",
    )
    ai_priority = fields.Integer(
        string="AI payment priority",
        default=100,
        help="Lower number = higher payment priority for AI treasury planning. "
             "Recommended: licenses 10, credits 20, loans 30, payroll 40.",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
    )
