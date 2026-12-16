# -*- coding: utf-8 -*-

from odoo import fields, models


class BoHiringApplicantFlexWage(models.Model):
    _name = 'bo.hiring.applicant.flex.wage'
    _description = 'Applicant Flex Wage Detail'
    _order = 'id'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
        ondelete='cascade',
        index=True,
    )
    salary_rule_id = fields.Many2one(
        'hr.salary.rule',
        string='Salary rule',
        domain="[('is_flex', '=', True)]",
    )
    fixed = fields.Boolean(string='Fixed')
    amount = fields.Float(string='Amount')
    percentage = fields.Float(string='Percentage', digits=(3, 2))
    description = fields.Text(string='Description')
