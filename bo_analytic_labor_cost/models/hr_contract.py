# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrContract(models.Model):
    _inherit = 'hr.contract'

    distribute_cost_all_projects = fields.Boolean(
        string='Distribute Cost to All Active Projects',
        copy=False,
        help='Distributes the monthly labor cost base '
             '((fix wage × salary %) + flex wage) equally across '
             'all active projects for each month.',
    )
    distribute_cost_by_project = fields.Boolean(
        string='Distribute Cost by Project Percentage',
        copy=False,
        help='Distributes the monthly labor cost base '
             '((fix wage × salary %) + flex wage) using the '
             'percentages defined per project below.',
    )
    project_cost_share_ids = fields.One2many(
        'hr.contract.project.cost.share',
        'contract_id',
        string='Project Cost Shares',
        copy=False,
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

    def _get_labor_cost_monthly_base(self, salary_percent):
        """Monthly cost base: (fix_wage × salary%/100) + flex_wage.

        Uses ``fix_wage_amount`` / ``flex_wage_amount`` from hr_destiny.
        """
        self.ensure_one()
        fix_wage = self.fix_wage_amount or 0.0
        flex_wage = self.flex_wage_amount or 0.0
        return fix_wage * (float(salary_percent) / 100.0) + flex_wage

    def copy(self, default=None):
        """Copy labor-cost distribution after create to avoid empty-share constraint.

        ``copy()`` creates the contract before One2many children exist, so if
        ``distribute_cost_by_project`` were True during create the constraint
        would fail (e.g. subcontract wizards calling ``contract.copy()``).
        """
        self.ensure_one()
        default = dict(default or {})
        share_commands = [
            (0, 0, {
                'project_id': share.project_id.id,
                'percentage': share.percentage,
            })
            for share in self.project_cost_share_ids
            if share.project_id
        ]
        was_by_project = self.distribute_cost_by_project
        was_all = self.distribute_cost_all_projects
        # Force clean flags on create; re-apply after with share lines.
        default['distribute_cost_by_project'] = False
        default['distribute_cost_all_projects'] = False
        default['project_cost_share_ids'] = []
        new_contract = super().copy(default)
        vals = {}
        if was_all:
            vals['distribute_cost_all_projects'] = True
        elif was_by_project and share_commands:
            vals['distribute_cost_by_project'] = True
            vals['project_cost_share_ids'] = share_commands
        if vals:
            new_contract.write(vals)
        return new_contract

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
