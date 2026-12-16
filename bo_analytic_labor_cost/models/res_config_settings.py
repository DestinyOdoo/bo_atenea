# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    labor_cost_salary_percent = fields.Float(
        string='Salary Percentage (%)',
        default=100.0,
        config_parameter='bo_analytic_labor_cost.salary_percent',
        help='Percentage applied to the contract fix wage. '
             'Monthly base = (fix wage × %) + flex wage.',
    )
    labor_cost_monthly_hours = fields.Float(
        string='Monthly Hours Base',
        default=160.0,
        config_parameter='bo_analytic_labor_cost.monthly_hours',
        help='Number of hours used to convert the monthly cost base into hourly rate.',
    )
