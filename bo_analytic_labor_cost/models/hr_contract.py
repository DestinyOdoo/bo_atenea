# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrContract(models.Model):
    _inherit = 'hr.contract'

    distribute_cost_all_projects = fields.Boolean(
        string='Distribute Cost to All Active Projects',
        help='Distributes the contract wage (× global salary %) equally across '
             'all active projects for each month.',
    )
    distribute_cost_by_project = fields.Boolean(
        string='Distribute Cost by Project Percentage',
        help='Distributes the contract wage (× global salary %) using the '
             'percentages defined per project below.',
    )
    project_cost_share_ids = fields.One2many(
        'hr.contract.project.cost.share',
        'contract_id',
        string='Project Cost Shares',
    )
    project_cost_share_total = fields.Float(
        string='Total Project %',
        compute='_compute_project_cost_share_total',
        digits=(16, 2),
    )

    @api.depends('project_cost_share_ids.percentage')
    def _compute_project_cost_share_total(self):
        for contract in self:
            contract.project_cost_share_total = sum(
                contract.project_cost_share_ids.mapped('percentage')
            )

    @api.constrains(
        'distribute_cost_all_projects',
        'distribute_cost_by_project',
    )
    def _check_cost_distribution_mode(self):
        for contract in self:
            if contract.distribute_cost_all_projects and contract.distribute_cost_by_project:
                raise ValidationError(_(
                    'You cannot enable both cost distribution options on the '
                    'same contract.'
                ))

    @api.constrains(
        'distribute_cost_by_project',
        'project_cost_share_ids',
        'project_cost_share_ids.percentage',
    )
    def _check_project_cost_share_total(self):
        for contract in self.filtered('distribute_cost_by_project'):
            total = sum(contract.project_cost_share_ids.mapped('percentage'))
            if contract.project_cost_share_ids and abs(total - 100.0) > 0.01:
                raise ValidationError(_(
                    'Project cost share percentages must total 100%%. '
                    'Current total: %(total)s%%',
                ) % {'total': total})
            if not contract.project_cost_share_ids:
                raise ValidationError(_(
                    'Add at least one project line when distributing cost '
                    'by project percentage.'
                ))
