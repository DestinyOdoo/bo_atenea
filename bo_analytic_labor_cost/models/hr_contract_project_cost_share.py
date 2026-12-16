# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrContractProjectCostShare(models.Model):
    _name = 'hr.contract.project.cost.share'
    _description = 'Contract Project Cost Share'
    _order = 'project_id'

    contract_id = fields.Many2one(
        'hr.contract',
        string='Contract',
        required=True,
        ondelete='cascade',
        index=True,
    )
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        required=True,
        index=True,
    )
    percentage = fields.Float(
        string='Percentage',
        digits=(16, 2),
        required=True,
        help='Percentage of the contract cost base ((fix × salary %) + flex) allocated to this project.',
    )
    company_id = fields.Many2one(
        related='contract_id.company_id',
        store=True,
        readonly=True,
    )

    _sql_constraints = [
        (
            'contract_project_unique',
            'unique(contract_id, project_id)',
            'Each project can only appear once per contract.',
        ),
        (
            'percentage_positive',
            'CHECK(percentage > 0)',
            'Percentage must be greater than zero.',
        ),
    ]
