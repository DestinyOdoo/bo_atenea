# -*- coding: utf-8 -*-

from calendar import monthrange
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoAnalyticProjectReport(models.Model):
    _name = 'bo.analytic.project.report'
    _description = 'Analytic Project Report'
    _order = 'create_date desc, id desc'

    name = fields.Char(
        string='Report',
        compute='_compute_name',
        store=True,
    )
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    state = fields.Selection(
        selection=[
            ('generated', 'Generated'),
            ('final', 'Final'),
        ],
        string='Status',
        default='generated',
        required=True,
        copy=False,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    line_ids = fields.One2many(
        'bo.analytic.project.report.line',
        'report_id',
        string='Lines',
    )
    line_count = fields.Integer(compute='_compute_totals')
    total_debit = fields.Monetary(compute='_compute_totals', currency_field='currency_id')
    total_credit = fields.Monetary(compute='_compute_totals', currency_field='currency_id')
    total_balance = fields.Monetary(compute='_compute_totals', currency_field='currency_id')
    currency_id = fields.Many2one(
        related='company_id.currency_id',
        store=True,
    )

    @api.depends('date_from', 'date_to', 'create_date')
    def _compute_name(self):
        for report in self:
            if report.date_from and report.date_to:
                report.name = _('Project report %(start)s to %(end)s') % {
                    'start': report.date_from,
                    'end': report.date_to,
                }
            elif report.date_from:
                report.name = _('Project report from %(start)s') % {
                    'start': report.date_from,
                }
            elif report.date_to:
                report.name = _('Project report until %(end)s') % {
                    'end': report.date_to,
                }
            else:
                report.name = _('Project report (full history)')

    @api.depends('line_ids.debit', 'line_ids.credit', 'line_ids.balance')
    def _compute_totals(self):
        for report in self:
            report.line_count = len(report.line_ids)
            report.total_debit = sum(report.line_ids.mapped('debit'))
            report.total_credit = sum(report.line_ids.mapped('credit'))
            report.total_balance = report.total_credit - report.total_debit

    def _check_can_reprocess(self):
        for report in self:
            if report.state == 'final':
                raise UserError(_(
                    'Final reports are read-only and cannot be reprocessed.'
                ))

    def action_set_final(self):
        self.write({'state': 'final'})
        return True

    def action_set_generated(self):
        """Reopen a Final report to Generated (special permission required)."""
        if not self.env.user.has_group(
            'bo_analytic_labor_cost.group_bo_analytic_labor_cost_reopen_final'
        ):
            raise UserError(_(
                'You do not have permission to reopen Final reports. '
                'Ask a user with the "Reopen Final Reports" access right.'
            ))
        self.write({'state': 'generated'})
        return True

    def action_reprocess(self):
        self._check_can_reprocess()
        for report in self:
            report.action_generate_lines()
        return True

    def unlink(self):
        if any(report.state == 'final' for report in self):
            raise UserError(_('Final reports cannot be deleted.'))
        return super().unlink()

    @api.model
    def _get_project_brand(self, project):
        if project and project.brand_id:
            return project.brand_id
        return self.env['res.partner.brand']

    @api.model
    def _get_project_leader(self, project):
        if project and project.leader_partner_id:
            return project.leader_partner_id
        return self.env['res.partner']

    @api.model
    def _get_project_reference(self, project):
        if not project:
            return False
        if 'sale_order_id' in project._fields and project.sale_order_id:
            order = project.sale_order_id
            return order.client_order_ref or order.name
        if project.analytic_account_id and project.analytic_account_id.code:
            return project.analytic_account_id.code
        return False

    @api.model
    def _amounts_from_labor_cost(self, amount):
        """Labor employee costs are reported as debit. Balance = credit - debit."""
        debit = amount
        credit = 0.0
        return debit, credit, credit - debit

    @api.model
    def _amounts_from_analytic_amount(self, amount):
        """Split analytic amount into debit/credit. Balance = credit - debit."""
        if amount >= 0:
            debit, credit = 0.0, amount
        else:
            debit, credit = -amount, 0.0
        return debit, credit, credit - debit

    @api.model
    def _resolve_analytic_account_from_line(self, line, account_ids):
        if line.account_id and line.account_id.id in account_ids:
            return line.account_id
        for field_name, field in line._fields.items():
            if field.type != 'many2one':
                continue
            if field.comodel_name != 'account.analytic.account':
                continue
            account = line[field_name]
            if account and account.id in account_ids:
                return account
        return self.env['account.analytic.account']

    @api.model
    def _get_general_account_from_analytic_line(self, analytic_line):
        if 'general_account_id' in analytic_line._fields and analytic_line.general_account_id:
            return analytic_line.general_account_id
        return self.env['account.account']

    @api.model
    def _get_move_partner_from_analytic_line(self, analytic_line):
        """Partner (third party) from the related journal item / analytic line."""
        if (
            'move_line_id' in analytic_line._fields
            and analytic_line.move_line_id
            and analytic_line.move_line_id.partner_id
        ):
            return analytic_line.move_line_id.partner_id
        if analytic_line.partner_id:
            return analytic_line.partner_id
        return self.env['res.partner']

    @api.model
    def _get_cost_expense_type(self, general_account, default=False):
        if general_account and general_account.cost_expense_type:
            return general_account.cost_expense_type
        return default

    @api.model
    def _get_salary_percent(self):
        return float(self.env['ir.config_parameter'].sudo().get_param(
            'bo_analytic_labor_cost.salary_percent',
            '100',
        ))

    @api.model
    def _month_in_report_range(self, year, month, date_from, date_to):
        month = int(month)
        period_start = date(year, month, 1)
        period_end = date(year, month, monthrange(year, month)[1])
        if not date_from and not date_to:
            return True
        range_start = date_from or date.min
        range_end = date_to or date.max
        return period_start <= range_end and period_end >= range_start

    @api.model
    def _iter_report_months(self, date_from, date_to, company_id):
        today = fields.Date.context_today(self)
        if not date_from and not date_to:
            # Full history: include open and closed contracts with distribution
            contracts = self.env['hr.contract'].search([
                ('company_id', 'in', [False, company_id]),
                ('state', 'in', ('open', 'close')),
                '|',
                ('distribute_cost_all_projects', '=', True),
                ('distribute_cost_by_project', '=', True),
            ], order='date_start asc', limit=1)
            if contracts and contracts.date_start:
                start = contracts.date_start.replace(day=1)
            else:
                start = date(today.year, 1, 1)
            end = today
        else:
            start = date_from or date(2000, 1, 1)
            end = date_to or today
        year, month = start.year, start.month
        end_year, end_month = end.year, end.month
        while (year, month) <= (end_year, end_month):
            yield year, month
            if month == 12:
                year += 1
                month = 1
            else:
                month += 1

    @api.model
    def _get_projects_linked_to_jira(self, company_id, require_analytic=False):
        """Odoo projects that have at least one related Jira project."""
        domain = [
            ('company_id', 'in', [False, company_id]),
            ('jira_project_ids', '!=', False),
        ]
        if require_analytic:
            domain.append(('analytic_account_id', '!=', False))
        return self.env['project.project'].search(domain)

    @api.model
    def _get_active_projects_for_month(self, company_id):
        return self._get_projects_linked_to_jira(company_id).filtered('active')

    @api.model
    def _get_contract_month_overlap_factor(self, contract, year, month):
        """Return fraction of the month (0..1) the contract was active."""
        period_start = date(year, month, 1)
        period_end = date(year, month, monthrange(year, month)[1])
        if not contract.date_start:
            return 0.0
        overlap_start = max(period_start, contract.date_start)
        overlap_end = min(period_end, contract.date_end or period_end)
        if overlap_end < overlap_start:
            return 0.0
        active_days = (overlap_end - overlap_start).days + 1
        return active_days / float(period_end.day)

    @api.model
    def _get_distribution_contracts_for_month(self, year, month, company_id):
        """Contracts active by date during the month (open or closed).

        Uses contract start/end dates, not only current state, so expired
        contracts still generate projections for months when they were active.
        """
        period_start = date(year, month, 1)
        period_end = date(year, month, monthrange(year, month)[1])
        return self.env['hr.contract'].search([
            ('company_id', 'in', [False, company_id]),
            ('state', 'in', ('open', 'close')),
            ('date_start', '<=', period_end),
            '|',
            ('date_end', '=', False),
            ('date_end', '>=', period_start),
            '|',
            ('distribute_cost_all_projects', '=', True),
            ('distribute_cost_by_project', '=', True),
        ])

    @api.model
    def _prepare_contract_labor_line_vals(self, contract, project, amount, line_date, label):
        employee = contract.employee_id
        debit, credit, balance = self._amounts_from_labor_cost(amount)
        return {
            'line_type': 'labor',
            'date': line_date,
            'project_id': project.id,
            'partner_id': project.partner_id.id,
            'brand_id': self._get_project_brand(project).id,
            'leader_partner_id': self._get_project_leader(project).id,
            'project_reference': self._get_project_reference(project),
            'analytic_account_id': (
                project.analytic_account_id.id
                if project.analytic_account_id else False
            ),
            'general_account_id': False,
            'move_partner_id': False,
            'cost_expense_type': 'cost',
            'employee_id': employee.id if employee else False,
            'name': label,
            'debit': debit,
            'credit': credit,
            'balance': balance,
            'currency_id': contract.currency_id.id,
            'company_id': contract.company_id.id,
            'contract_id': contract.id,
        }

    def _prepare_contract_distribution_labor_lines(self):
        self.ensure_one()
        vals_list = []
        salary_percent = self._get_salary_percent()
        for year, month in self._iter_report_months(
            self.date_from,
            self.date_to,
            self.company_id.id,
        ):
            if not self._month_in_report_range(
                year, month, self.date_from, self.date_to,
            ):
                continue
            line_date = date(
                year, month, monthrange(year, month)[1],
            )
            contracts = self._get_distribution_contracts_for_month(
                year, month, self.company_id.id,
            )
            for contract in contracts:
                factor = self._get_contract_month_overlap_factor(
                    contract, year, month,
                )
                if factor <= 0:
                    continue
                employee_name = (
                    contract.employee_id.name if contract.employee_id else _('Employee')
                )
                cost_base = (
                    contract._get_labor_cost_monthly_base(salary_percent) * factor
                )
                if contract.distribute_cost_all_projects:
                    projects = self._get_active_projects_for_month(
                        self.company_id.id,
                    )
                    if not projects:
                        continue
                    amount_per_project = cost_base / len(projects)
                    for project in projects:
                        vals_list.append(self._prepare_contract_labor_line_vals(
                            contract,
                            project,
                            amount_per_project,
                            line_date,
                            _('Contract distribution (all projects): %s — %s') % (
                                employee_name,
                                project.name,
                            ),
                        ))
                elif contract.distribute_cost_by_project:
                    for share in contract.project_cost_share_ids:
                        project = share.project_id
                        if not project or not project.jira_project_ids:
                            continue
                        amount = cost_base * share.percentage / 100.0
                        vals_list.append(self._prepare_contract_labor_line_vals(
                            contract,
                            project,
                            amount,
                            line_date,
                            _('Contract distribution: %s — %s (%s%%)') % (
                                employee_name,
                                project.name,
                                share.percentage,
                            ),
                        ))
        return vals_list

    @api.model
    def _labor_period_overlaps(self, year, month, date_from, date_to):
        return self._month_in_report_range(year, month, date_from, date_to)

    def _prepare_analytic_line_vals_list(self):
        self.ensure_one()
        projects = self._get_projects_linked_to_jira(
            self.company_id.id,
            require_analytic=True,
        )
        if not projects:
            return []

        account_to_project = {
            project.analytic_account_id.id: project
            for project in projects
        }
        domain = [
            ('company_id', 'in', [False, self.company_id.id]),
        ]
        if self.date_from:
            domain.append(('date', '>=', self.date_from))
        if self.date_to:
            domain.append(('date', '<=', self.date_to))

        analytic_lines = self.env['account.analytic.line'].search(domain)
        vals_list = []
        for analytic_line in analytic_lines:
            account = self._resolve_analytic_account_from_line(
                analytic_line,
                set(account_to_project.keys()),
            )
            if not account:
                continue
            project = account_to_project[account.id]
            debit, credit, balance = self._amounts_from_analytic_amount(
                analytic_line.amount,
            )
            general_account = self._get_general_account_from_analytic_line(
                analytic_line,
            )
            move_partner = self._get_move_partner_from_analytic_line(
                analytic_line,
            )
            vals_list.append({
                'line_type': 'analytic',
                'date': analytic_line.date,
                'project_id': project.id,
                'partner_id': project.partner_id.id,
                'brand_id': self._get_project_brand(project).id,
                'leader_partner_id': self._get_project_leader(project).id,
                'project_reference': self._get_project_reference(project),
                'analytic_account_id': account.id,
                'general_account_id': general_account.id if general_account else False,
                'move_partner_id': move_partner.id if move_partner else False,
                'cost_expense_type': self._get_cost_expense_type(general_account),
                'name': analytic_line.name,
                'debit': debit,
                'credit': credit,
                'balance': balance,
                'currency_id': analytic_line.currency_id.id,
                'company_id': self.company_id.id,
                'analytic_line_id': analytic_line.id,
            })
        return vals_list

    def _prepare_labor_line_vals_list(self):
        self.ensure_one()
        LaborCost = self.env['bo.analytic.labor.cost']
        domain = [('company_id', 'in', [False, self.company_id.id])]
        labor_lines = LaborCost.search(domain)
        vals_list = []
        for labor in labor_lines:
            if not self._labor_period_overlaps(
                labor.year,
                labor.month,
                self.date_from,
                self.date_to,
            ):
                continue
            project = labor.odoo_project_id
            if not project or not project.jira_project_ids:
                continue
            line_date = date(
                labor.year,
                int(labor.month),
                monthrange(labor.year, int(labor.month))[1],
            )
            employee_name = labor.employee_id.name or _('Employee')
            debit, credit, balance = self._amounts_from_labor_cost(labor.total_cost)
            analytic_account = (
                labor.analytic_account_id
                or project.analytic_account_id
            )
            vals_list.append({
                'line_type': 'labor',
                'date': line_date,
                'project_id': project.id,
                'partner_id': project.partner_id.id,
                'brand_id': self._get_project_brand(project).id,
                'leader_partner_id': self._get_project_leader(project).id,
                'project_reference': self._get_project_reference(project),
                'analytic_account_id': analytic_account.id if analytic_account else False,
                'general_account_id': False,
                'move_partner_id': False,
                'cost_expense_type': 'cost',
                'employee_id': labor.employee_id.id,
                'hours': labor.hours,
                'hourly_rate': labor.hourly_rate,
                'name': _('Labor cost: %s (%s h x %s)') % (
                    employee_name,
                    labor.hours,
                    labor.hourly_rate,
                ),
                'debit': debit,
                'credit': credit,
                'balance': balance,
                'currency_id': labor.currency_id.id,
                'company_id': self.company_id.id,
                'labor_cost_id': labor.id,
            })
        return vals_list

    def action_generate_lines(self):
        self.ensure_one()
        self._check_can_reprocess()
        Line = self.env['bo.analytic.project.report.line']
        self.line_ids.unlink()
        vals_list = (
            self._prepare_analytic_line_vals_list()
            + self._prepare_labor_line_vals_list()
            + self._prepare_contract_distribution_labor_lines()
        )
        for vals in vals_list:
            vals['report_id'] = self.id
        if vals_list:
            Line.create(vals_list)
        return True

    @api.model
    def create_report(self, date_from=False, date_to=False):
        if date_from and date_to and date_from > date_to:
            raise UserError(_('Start date must be before end date.'))
        report = self.create({
            'date_from': date_from,
            'date_to': date_to,
            'company_id': self.env.company.id,
            'state': 'generated',
        })
        report.action_generate_lines()
        return report

    def action_open_lines(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'bo.analytic.project.report.line',
            'view_mode': 'tree,pivot,graph,form',
            'domain': [('report_id', '=', self.id)],
            'context': {
                'search_default_group_project': 1,
            },
        }

    def action_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'bo.analytic.project.report',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_open_dashboard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'bo_analytic_project_dashboard',
            'name': _('Project Cost Control Panel'),
            'context': {
                'default_report_id': self.id,
            },
        }


class BoAnalyticProjectReportLine(models.Model):
    _name = 'bo.analytic.project.report.line'
    _description = 'Analytic Project Report Line'
    _order = 'date desc, project_id, line_type, id'

    report_id = fields.Many2one(
        'bo.analytic.project.report',
        string='Report',
        required=True,
        ondelete='cascade',
        index=True,
    )
    report_state = fields.Selection(
        related='report_id.state',
        string='Report Status',
        store=True,
    )
    line_type = fields.Selection(
        selection=[
            ('analytic', 'Analytic Line'),
            ('labor', 'Labor Cost'),
        ],
        required=True,
        index=True,
    )
    date = fields.Date(required=True, index=True)
    project_id = fields.Many2one(
        'project.project',
        string='Project',
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        index=True,
    )
    brand_id = fields.Many2one(
        'res.partner.brand',
        string='Brand',
        index=True,
    )
    leader_partner_id = fields.Many2one(
        'res.partner',
        string='Project Leader',
        index=True,
    )
    project_reference = fields.Char(
        string='Reference',
        index=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account',
        string='Analytic Account',
        index=True,
    )
    general_account_id = fields.Many2one(
        'account.account',
        string='Financial Account',
        index=True,
    )
    move_partner_id = fields.Many2one(
        'res.partner',
        string='Third Party',
        index=True,
        help='Partner from the related journal item (accounting entry).',
    )
    cost_expense_type = fields.Selection(
        selection=[
            ('cost', 'Cost'),
            ('expense', 'Expense'),
            ('income', 'Income'),
        ],
        string='Cost / Expense / Income',
        index=True,
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        index=True,
    )
    hours = fields.Float(digits=(16, 2))
    hourly_rate = fields.Monetary(currency_field='currency_id')
    name = fields.Char(string='Description', required=True)
    debit = fields.Monetary(currency_field='currency_id')
    credit = fields.Monetary(currency_field='currency_id')
    balance = fields.Monetary(
        compute='_compute_balance',
        store=True,
        currency_field='currency_id',
    )
    income_amount = fields.Monetary(
        compute='_compute_type_amounts',
        store=True,
        currency_field='currency_id',
        string='Income Amount',
    )
    cost_amount = fields.Monetary(
        compute='_compute_type_amounts',
        store=True,
        currency_field='currency_id',
        string='Cost Amount',
    )
    expense_amount = fields.Monetary(
        compute='_compute_type_amounts',
        store=True,
        currency_field='currency_id',
        string='Expense Amount',
    )
    currency_id = fields.Many2one('res.currency', string='Currency')
    company_id = fields.Many2one('res.company', string='Company', index=True)
    analytic_line_id = fields.Many2one(
        'account.analytic.line',
        string='Source Analytic Line',
        ondelete='set null',
    )
    labor_cost_id = fields.Many2one(
        'bo.analytic.labor.cost',
        string='Source Labor Cost',
        ondelete='set null',
    )
    contract_id = fields.Many2one(
        'hr.contract',
        string='Source Contract',
        ondelete='set null',
    )

    @api.depends('debit', 'credit')
    def _compute_balance(self):
        for line in self:
            line.balance = (line.credit or 0.0) - (line.debit or 0.0)

    @api.depends('cost_expense_type', 'debit', 'balance')
    def _compute_type_amounts(self):
        for line in self:
            line.income_amount = (
                line.balance if line.cost_expense_type == 'income' else 0.0
            )
            line.cost_amount = (
                line.debit if line.cost_expense_type == 'cost' else 0.0
            )
            line.expense_amount = (
                line.debit if line.cost_expense_type == 'expense' else 0.0
            )

    def write(self, vals):
        if any(line.report_id.state == 'final' for line in self):
            raise UserError(_(
                'Final reports are read-only and cannot be modified.'
            ))
        return super().write(vals)

    def unlink(self):
        if any(line.report_id.state == 'final' for line in self):
            raise UserError(_(
                'Final reports are read-only and cannot be modified.'
            ))
        return super().unlink()
