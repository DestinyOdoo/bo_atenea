
from odoo import models, fields


class HrSalaryRuleCategory(models.Model):
    """Overwrite the Hr Salary Rule Category."""

    _inherit = "hr.salary.rule.category"

    active = fields.Boolean(default=True)
