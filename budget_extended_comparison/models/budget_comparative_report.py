# -*- coding: utf-8 -*-
from odoo import models, fields, api


class BudgetComparativeReport(models.TransientModel):
    _name = "budget.comparative.report"
    _description = "Budget Comparative Report"

    concept_id = fields.Many2one(
        "budget.concept", string="Budget Concept", readonly=True
    )
    budgeted_value = fields.Monetary(string="Budgeted Value", readonly=True)
    budgeted_value_calculated = fields.Monetary(
        string="Budgeted Value (Calc)", readonly=True
    )
    actual_value = fields.Monetary(string="Actual Value", readonly=True)
    difference = fields.Monetary(
        string="Difference", compute="_compute_difference", store=True, readonly=True
    )
    difference_percentage = fields.Float(
        string="Difference %", compute="_compute_difference", store=True, readonly=True
    )

    budget_status = fields.Selection(
        [
            ("over", "Over Budget"),
            ("under", "Under Budget"),
            ("on", "On Budget"),
        ],
        string="Budget Status",
        compute="_compute_difference",
        store=True,
        readonly=True,
    )

    account_id = fields.Many2one(
        "account.account", string="Accounting Account", readonly=True
    )
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    date_from = fields.Date(string="Start Date", readonly=True)
    date_to = fields.Date(string="End Date", readonly=True)
    budget_line_id = fields.Many2one(
        "crossovered.budget.lines", string="Budget Line", readonly=True
    )
    configuration_line_id = fields.Many2one(
        "configuration.budget.lines",
        string="Budget Config Line",
        ondelete="cascade",
        readonly=True,
    )
    category_id = fields.Many2one("budget.category", string="Category", readonly=True)
    subcategory_id = fields.Many2one(
        "budget.subcategory", string="Subcategory", readonly=True
    )

    @api.depends("budgeted_value", "actual_value")
    def _compute_difference(self):
        for rec in self:
            rec.difference = rec.budgeted_value - rec.actual_value
            rec.difference_percentage = (
                (rec.difference / abs(rec.budgeted_value)) * 100
                if rec.budgeted_value
                else 0.0
            )

            if rec.difference < 0:
                rec.budget_status = "over"
            elif rec.difference > 0:
                rec.budget_status = "under"
            else:
                rec.budget_status = "on"
