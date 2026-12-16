# -*- coding: utf-8 -*-

from odoo import fields, models


class CfExpenseType(models.Model):
    """Expense type for cash flow payment rules (payroll, loan, tax, etc.)."""

    _name = "cf.expense.type"
    _description = "Cash Flow Expense Type"
    _order = "sequence, code"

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
    active = fields.Boolean(
        string="Active",
        default=True,
    )
