# -*- coding: utf-8 -*-

from calendar import monthrange
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoAnalyticLaborCost(models.Model):
    _name = 'bo.analytic.labor.cost'
    _description = 'Worklog Labor Cost'
    _order = 'year desc, month desc, employee_id, source_project_id'

    worklog_line_id = fields.Many2one(
        'bo.jira.worklog.line',
        string='Worklog Line',
        required=True,
        ondelete='cascade',
        index=True,
    )
    worklog_user_id = fields.Many2one(
        related='worklog_line_id.jira_user_id',
        store=True,
        readonly=True,
        string='Worklog User',
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        index=True,
        readonly=True,
    )
    year = fields.Integer(required=True, index=True, readonly=True)
    month = fields.Selection(
        selection=[
            ('1', 'January'),
            ('2', 'February'),
            ('3', 'March'),
            ('4', 'April'),
            ('5', 'May'),
            ('6', 'June'),
            ('7', 'July'),
            ('8', 'August'),
            ('9', 'September'),
            ('10', 'October'),
            ('11', 'November'),
            ('12', 'December'),
        ],
        required=True,
        index=True,
        readonly=True,
    )
    period_display = fields.Char(
        string='Period',
        compute='_compute_period_display',
    )
    hours = fields.Float(
        string='Hours',
        digits=(16, 2),
        readonly=True,
    )
    source_project_id = fields.Many2one(
        'bo.jira.project',
        string='Source Project',
        required=True,
        readonly=True,
        index=True,
    )
    odoo_project_id = fields.Many2one(
        'project.project',
        string='Odoo Project',
        readonly=True,
        index=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account',
        string='Analytic Account',
        readonly=True,
        index=True,
    )
    contract_id = fields.Many2one(
        'hr.contract',
        string='Contract',
        readonly=True,
    )
    contract_wage = fields.Monetary(
        string='Labor Cost Base',
        currency_field='currency_id',
        readonly=True,
        help='Monthly base used for the calculation: '
             '(fix wage × salary %) + flex wage.',
    )
    fix_wage_amount = fields.Monetary(
        string='Fix Wage',
        currency_field='currency_id',
        readonly=True,
    )
    flex_wage_amount = fields.Monetary(
        string='Flex Wage',
        currency_field='currency_id',
        readonly=True,
    )
    salary_percent = fields.Float(
        string='Salary %',
        digits=(16, 2),
        readonly=True,
        help='Percentage applied only to fix wage for the hourly cost calculation.',
    )
    monthly_hours = fields.Float(
        string='Monthly Hours Base',
        digits=(16, 2),
        readonly=True,
        default=160.0,
        help='Base hours used to convert monthly cost base into hourly rate.',
    )
    hourly_rate = fields.Monetary(
        string='Hourly Rate',
        currency_field='currency_id',
        readonly=True,
        help='((Fix wage × Salary %) + Flex wage) / Monthly hours base.',
    )
    total_cost = fields.Monetary(
        string='Total Cost',
        currency_field='currency_id',
        readonly=True,
        help='Hours × Hourly rate.',
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        readonly=True,
        default=lambda self: self.env.company,
    )
    last_sync_date = fields.Datetime(
        string='Last Calculation',
        readonly=True,
    )

    _sql_constraints = [
        (
            'worklog_line_unique',
            'unique(worklog_line_id)',
            'A cost line already exists for this worklog line.',
        ),
    ]

    def _compute_period_display(self):
        month_names = dict(self._fields['month'].selection)
        for record in self:
            record.period_display = '%s/%s' % (
                month_names.get(record.month, record.month),
                record.year,
            )

    @api.model
    def _get_period_bounds(self, year, month):
        month = int(month)
        period_start = date(year, month, 1)
        period_end = date(year, month, monthrange(year, month)[1])
        return period_start, period_end

    @api.model
    def _get_salary_percent(self):
        return float(self.env['ir.config_parameter'].sudo().get_param(
            'bo_analytic_labor_cost.salary_percent',
            '100',
        ))

    @api.model
    def _get_monthly_hours(self):
        return float(self.env['ir.config_parameter'].sudo().get_param(
            'bo_analytic_labor_cost.monthly_hours',
            '160',
        ))

    @api.model
    def _get_active_contract(self, employee, year, month):
        """Contract active by dates during the period (open or closed).

        Closed/expired contracts are included when date_start/date_end
        overlap the requested month, so historical costs remain correct.
        """
        period_start, period_end = self._get_period_bounds(year, month)
        return self.env['hr.contract'].search([
            ('employee_id', '=', employee.id),
            ('state', 'in', ('open', 'close')),
            ('date_start', '<=', period_end),
            '|',
            ('date_end', '=', False),
            ('date_end', '>=', period_start),
        ], order='date_start desc', limit=1)

    @api.model
    def _compute_hourly_rate(self, cost_base, monthly_hours):
        if not monthly_hours:
            raise UserError(_('Monthly hours base must be greater than zero.'))
        return cost_base / monthly_hours

    @api.model
    def _prepare_cost_vals_from_worklog(self, worklog_line, salary_percent, monthly_hours):
        employee = worklog_line.employee_id
        if not employee:
            return False, _('missing employee')

        # Ensure Jira↔Odoo link by name before accepting the worklog
        if worklog_line.jira_project_id and not worklog_line.odoo_project_id:
            worklog_line.jira_project_id._link_odoo_project_by_name()
            worklog_line.invalidate_recordset(['odoo_project_id'])

        if not worklog_line.odoo_project_id:
            return False, _('Jira project not linked to an Odoo project')

        contract = self._get_active_contract(
            employee,
            worklog_line.year,
            int(worklog_line.month),
        )
        if not contract:
            return False, _('missing contract for period')

        fix_wage = contract.fix_wage_amount or 0.0
        flex_wage = contract.flex_wage_amount or 0.0
        cost_base = contract._get_labor_cost_monthly_base(salary_percent)
        hourly_rate = self._compute_hourly_rate(cost_base, monthly_hours)
        odoo_project = worklog_line.odoo_project_id
        analytic_account = odoo_project.analytic_account_id

        return {
            'worklog_line_id': worklog_line.id,
            'employee_id': employee.id,
            'year': worklog_line.year,
            'month': worklog_line.month,
            'hours': worklog_line.hours,
            'source_project_id': worklog_line.jira_project_id.id,
            'odoo_project_id': odoo_project.id,
            'analytic_account_id': analytic_account.id if analytic_account else False,
            'contract_id': contract.id,
            'contract_wage': cost_base,
            'fix_wage_amount': fix_wage,
            'flex_wage_amount': flex_wage,
            'salary_percent': salary_percent,
            'monthly_hours': monthly_hours,
            'hourly_rate': hourly_rate,
            'total_cost': worklog_line.hours * hourly_rate,
            'currency_id': contract.currency_id.id,
            'company_id': contract.company_id.id,
            'last_sync_date': fields.Datetime.now(),
        }, False

    @api.model
    def sync_cost_lines_for_period(self, year, month):
        WorklogLine = self.env['bo.jira.worklog.line']
        salary_percent = self._get_salary_percent()
        monthly_hours = self._get_monthly_hours()
        if monthly_hours <= 0:
            raise UserError(_('Monthly hours base must be greater than zero.'))

        worklog_lines = WorklogLine.search([
            ('year', '=', year),
            ('month', '=', str(month)),
        ])

        created = updated = skipped = 0
        skip_reasons = {}

        for worklog_line in worklog_lines:
            vals, skip_reason = self._prepare_cost_vals_from_worklog(
                worklog_line,
                salary_percent,
                monthly_hours,
            )
            if not vals:
                skipped += 1
                skip_reasons[skip_reason] = skip_reasons.get(skip_reason, 0) + 1
                continue

            existing = self.search([
                ('worklog_line_id', '=', worklog_line.id),
            ], limit=1)
            if existing:
                existing.write(vals)
                updated += 1
            else:
                self.create(vals)
                created += 1

        return {
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'skip_reasons': skip_reasons,
            'year': year,
            'month': month,
            'total_worklogs': len(worklog_lines),
        }
