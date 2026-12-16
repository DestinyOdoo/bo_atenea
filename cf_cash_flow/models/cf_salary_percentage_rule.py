# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CfSalaryPercentageRule(models.Model):
    """Salary percentage rule for cash flow projection."""

    _name = "cf.salary.percentage.rule"
    _description = "Salary Percentage Rule"
    _order = "sequence, name"

    name = fields.Char(
        string="Name",
        required=True,
    )
    description = fields.Text(
        string="Description",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
    )
    percentage = fields.Float(
        string="Percentage (%)",
        required=True,
        help="Percentage to apply on the contract base field (e.g. 8.33 for bonus).",
    )
    base_field = fields.Selection(
        selection=[
            ("wage", "Total Wage (wage)"),
            ("fix_wage_amount", "Fixed Wage (fix_wage_amount)"),
            ("flex_wage_amount", "Variable Wage (flex_wage_amount)"),
        ],
        string="Base field",
        required=True,
        default="wage",
        help="Contract field on which the percentage is applied.",
    )
    extra_amount = fields.Monetary(
        string="Extra amount",
        default=0.0,
        currency_field="currency_id",
        help="Fixed amount to add to the percentage result when the salary condition is met.",
    )
    salary_condition_operator = fields.Selection(
        selection=[
            ("always", "Always add"),
            (">=", ">="),
            ("<=", "<="),
            (">", ">"),
            ("<", "<"),
            ("=", "="),
        ],
        string="Salary condition",
        default="always",
        help="Operator to compare salary (base field) with the threshold. "
             "Extra amount is added per contract when the condition is met.",
    )
    salary_condition_value = fields.Float(
        string="Salary threshold",
        default=0.0,
        help="Threshold value for the salary condition. Used when operator is not 'Always add'.",
    )
    configuration_id = fields.Many2one(
        comodel_name="cf.payment.configuration",
        string="Payment configuration",
        required=True,
        ondelete="cascade",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="configuration_id.currency_id",
        string="Currency",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="configuration_id.company_id",
        store=True,
        readonly=True,
    )

    def _contract_meets_salary_condition(self, base_value):
        """Return True if base_value meets the rule's salary condition."""
        self.ensure_one()
        if self.salary_condition_operator == "always":
            return True
        op = self.salary_condition_operator
        threshold = self.salary_condition_value
        if op == ">=":
            return (base_value or 0) >= threshold
        if op == "<=":
            return (base_value or 0) <= threshold
        if op == ">":
            return (base_value or 0) > threshold
        if op == "<":
            return (base_value or 0) < threshold
        if op == "=":
            return (base_value or 0) == threshold
        return False

    @api.constrains("percentage")
    def _check_percentage(self):
        for rule in self:
            if rule.percentage < 0 or rule.percentage > 100:
                raise ValidationError(
                    _("The percentage must be between 0 and 100.")
                )
