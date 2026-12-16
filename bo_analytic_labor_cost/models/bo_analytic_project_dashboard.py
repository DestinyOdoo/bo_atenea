# -*- coding: utf-8 -*-

import base64
import io
from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang


class BoAnalyticProjectDashboard(models.TransientModel):
    _name = 'bo.analytic.project.dashboard'
    _description = 'Project Cost Control Panel'

    report_id = fields.Many2one(
        'bo.analytic.project.report',
        string='Report',
        required=True,
    )
    partner_id = fields.Many2one('res.partner', string='Customer')
    brand_id = fields.Many2one('res.partner.brand', string='Brand')
    project_id = fields.Many2one('project.project', string='Project')
    employee_id = fields.Many2one('hr.employee', string='Employee')
    move_partner_id = fields.Many2one('res.partner', string='Cost Third Party')
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')

    @api.model
    def _line_domain(self, filters):
        report_id = filters.get('report_id')
        if not report_id:
            raise UserError(_('Please select a project report.'))
        domain = [('report_id', '=', report_id)]
        if filters.get('partner_id'):
            domain.append(('partner_id', '=', filters['partner_id']))
        if filters.get('brand_id'):
            domain.append(('brand_id', '=', filters['brand_id']))
        if filters.get('project_id'):
            domain.append(('project_id', '=', filters['project_id']))
        if filters.get('employee_id'):
            domain.append(('employee_id', '=', filters['employee_id']))
        if filters.get('move_partner_id'):
            domain.append(('move_partner_id', '=', filters['move_partner_id']))
        if filters.get('date_from'):
            domain.append(('date', '>=', filters['date_from']))
        if filters.get('date_to'):
            domain.append(('date', '<=', filters['date_to']))
        return domain

    @api.model
    def _get_currency(self, report):
        return report.currency_id or report.company_id.currency_id or self.env.company.currency_id

    @api.model
    def _format_amount(self, amount, currency):
        return formatLang(self.env, amount, currency_obj=currency)

    @api.model
    def _compute_margin(self, income, ebitda):
        """EBITDA margin %. Negative when EBITDA is negative."""
        if income:
            return ebitda / income * 100.0
        return 0.0

    @api.model
    def _format_margin_display(self, margin):
        """Always show explicit sign (+/-) for margin percentages."""
        return '%+.1f%%' % (margin or 0.0)

    @api.model
    def _build_metrics_payload(self, agg, currency):
        return {
            'income': agg['income'],
            'cost': agg['cost'],
            'expense': agg['expense'],
            'ebitda': agg['ebitda'],
            'margin': agg['margin'],
            'income_display': self._format_amount(agg['income'], currency),
            'cost_display': self._format_amount(agg['cost'], currency),
            'expense_display': self._format_amount(agg['expense'], currency),
            'ebitda_display': self._format_amount(agg['ebitda'], currency),
            'margin_display': self._format_margin_display(agg['margin']),
        }

    @api.model
    def get_filter_options(self, report_id=False, partner_id=False):
        Report = self.env['bo.analytic.project.report']
        reports = Report.search([], order='create_date desc, id desc')
        lines = self.env['bo.analytic.project.report.line']
        domain = [('report_id', '=', report_id)] if report_id else []
        if report_id:
            lines = lines.search(domain)

        def _options(records, name_field='display_name'):
            return [
                {'id': rec.id, 'name': rec[name_field] or rec.display_name}
                for rec in records
            ]

        partners = lines.mapped('partner_id') if report_id else self.env['res.partner']
        brands = lines.mapped('brand_id') if report_id else self.env['res.partner.brand']
        if partner_id:
            brands = brands.filtered(lambda brand: brand.partner_id.id == partner_id)
        projects = lines.mapped('project_id') if report_id else self.env['project.project']
        if partner_id:
            projects = projects.filtered(
                lambda project: project.partner_id.id == partner_id
            )
        employees = lines.mapped('employee_id') if report_id else self.env['hr.employee']
        third_parties = (
            lines.mapped('move_partner_id') if report_id else self.env['res.partner']
        )
        return {
            'reports': [
                {
                    'id': report.id,
                    'name': report.name,
                    'state': report.state,
                    'date_from': report.date_from,
                    'date_to': report.date_to,
                }
                for report in reports
            ],
            'partners': _options(partners),
            'brands': _options(brands),
            'projects': _options(projects),
            'employees': _options(employees),
            'move_partners': _options(third_parties),
        }

    @api.model
    def _aggregate_lines(self, lines):
        income = sum(lines.mapped('income_amount'))
        cost = sum(lines.mapped('cost_amount'))
        expense = sum(lines.mapped('expense_amount'))
        ebitda = income - cost - expense
        margin = self._compute_margin(income, ebitda)
        return {
            'income': income,
            'cost': cost,
            'expense': expense,
            'ebitda': ebitda,
            'margin': margin,
        }

    @api.model
    def _monthly_series(self, lines, amount_field):
        buckets = defaultdict(float)
        for line in lines:
            if not line.date:
                continue
            key = date(line.date.year, line.date.month, 1)
            buckets[key] += getattr(line, amount_field) or 0.0
        if not buckets:
            return []
        return [buckets[key] for key in sorted(buckets.keys())]

    @api.model
    def get_dashboard_data(self, filters):
        filters = filters or {}
        report = self.env['bo.analytic.project.report'].browse(filters.get('report_id'))
        if not report.exists():
            raise UserError(_('Please select a project report.'))

        lines = self.env['bo.analytic.project.report.line'].search(
            self._line_domain(filters),
        )
        currency = self._get_currency(report)
        totals = self._aggregate_lines(lines)

        # KPI sparkline series
        income_series = self._monthly_series(lines, 'income_amount')
        cost_series = self._monthly_series(lines, 'cost_amount')
        expense_series = self._monthly_series(lines, 'expense_amount')
        ebitda_series = []
        months = sorted({
            date(line.date.year, line.date.month, 1)
            for line in lines if line.date
        })
        for month_start in months:
            month_lines = lines.filtered(
                lambda line, m=month_start: line.date
                and line.date.year == m.year
                and line.date.month == m.month
            )
            month_tot = self._aggregate_lines(month_lines)
            ebitda_series.append(month_tot['ebitda'])

        # EBITDA by customer (include lines without customer)
        by_customer = []
        for partner in lines.mapped('partner_id'):
            partner_lines = lines.filtered(lambda line, p=partner: line.partner_id == p)
            agg = self._aggregate_lines(partner_lines)
            by_customer.append({
                'id': partner.id,
                'name': partner.display_name or _('Undefined'),
                'ebitda': agg['ebitda'],
            })
        no_partner_lines = lines.filtered(lambda line: not line.partner_id)
        if no_partner_lines:
            agg = self._aggregate_lines(no_partner_lines)
            by_customer.append({
                'id': False,
                'name': _('Undefined'),
                'ebitda': agg['ebitda'],
            })
        by_customer.sort(key=lambda item: item['ebitda'], reverse=True)

        # Income vs cost/expense by project (include lines without project)
        by_project = []
        for project in lines.mapped('project_id'):
            project_lines = lines.filtered(lambda line, p=project: line.project_id == p)
            agg = self._aggregate_lines(project_lines)
            by_project.append({
                'id': project.id,
                'name': project.display_name or _('Undefined'),
                'income': agg['income'],
                'cost': agg['cost'],
                'expense': agg['expense'],
                'ebitda': agg['ebitda'],
            })
        no_project_lines = lines.filtered(lambda line: not line.project_id)
        if no_project_lines:
            agg = self._aggregate_lines(no_project_lines)
            by_project.append({
                'id': False,
                'name': _('Undefined'),
                'income': agg['income'],
                'cost': agg['cost'],
                'expense': agg['expense'],
                'ebitda': agg['ebitda'],
            })
        by_project.sort(key=lambda item: item['name'] or '')

        # Cost distribution by third party
        by_third_party = []
        cost_lines = lines.filtered(lambda line: line.cost_amount)
        for partner in cost_lines.mapped('move_partner_id'):
            partner_lines = cost_lines.filtered(
                lambda line, p=partner: line.move_partner_id == p
            )
            amount = sum(partner_lines.mapped('cost_amount'))
            by_third_party.append({
                'id': partner.id if partner else False,
                'name': partner.display_name if partner else _('Undefined'),
                'amount': amount,
            })
        undefined_cost = sum(
            cost_lines.filtered(lambda line: not line.move_partner_id).mapped('cost_amount')
        )
        if undefined_cost:
            by_third_party.append({
                'id': False,
                'name': _('Undefined'),
                'amount': undefined_cost,
            })
        by_third_party.sort(key=lambda item: item['amount'], reverse=True)

        # Detail table by customer / brand / project
        detail_map = {}
        for line in lines:
            key = (
                line.partner_id.id,
                line.brand_id.id,
                line.project_id.id,
                line.leader_partner_id.id,
            )
            if key not in detail_map:
                detail_map[key] = {
                    'partner': line.partner_id.display_name or '',
                    'brand': line.brand_id.display_name or '',
                    'project': line.project_id.display_name or '',
                    'leader': line.leader_partner_id.display_name or '',
                    'partner_id': line.partner_id.id,
                    'brand_id': line.brand_id.id,
                    'project_id': line.project_id.id,
                    'lines': self.env['bo.analytic.project.report.line'],
                }
            detail_map[key]['lines'] |= line

        detail_rows = []
        for row in detail_map.values():
            agg = self._aggregate_lines(row['lines'])
            metrics = self._build_metrics_payload(agg, currency)
            detail_rows.append({
                'partner': row['partner'],
                'brand': row['brand'],
                'project': row['project'],
                'leader': row['leader'],
                'income_series': self._monthly_series(row['lines'], 'income_amount'),
                'cost_series': self._monthly_series(row['lines'], 'cost_amount'),
                'expense_series': self._monthly_series(row['lines'], 'expense_amount'),
                **metrics,
            })
        detail_rows.sort(key=lambda item: (item['partner'], item['brand'], item['project']))

        totals_metrics = self._build_metrics_payload(totals, currency)

        return {
            'report': {
                'id': report.id,
                'name': report.name,
                'state': report.state,
                'date_from': report.date_from,
                'date_to': report.date_to,
            },
            'currency': {
                'id': currency.id,
                'symbol': currency.symbol,
                'position': currency.position,
                'decimal_places': currency.decimal_places,
            },
            'kpis': {
                **totals_metrics,
                'income_series': income_series,
                'cost_series': cost_series,
                'expense_series': expense_series,
                'ebitda_series': ebitda_series,
            },
            'ebitda_by_customer': by_customer,
            'by_project': by_project,
            'by_third_party': by_third_party,
            'detail_rows': detail_rows,
            'totals': totals_metrics,
        }

    @api.model
    def export_excel(self, filters):
        try:
            import xlsxwriter
        except ImportError as exc:
            raise UserError(_(
                'The Python library xlsxwriter is required to export Excel files.'
            )) from exc

        data = self.get_dashboard_data(filters)
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(_('Dashboard'))
        header = workbook.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': 'white'})
        money = workbook.add_format({'num_format': '#,##0.00'})
        percent = workbook.add_format({'num_format': '0.0%'})
        positive = workbook.add_format({'num_format': '#,##0.00', 'bg_color': '#C6EFCE'})

        sheet.write(0, 0, _('Project Cost Control Panel'), header)
        sheet.write(1, 0, data['report']['name'])
        sheet.write(2, 0, _('Income'))
        sheet.write(2, 1, data['kpis']['income'], money)
        sheet.write(3, 0, _('Costs'))
        sheet.write(3, 1, data['kpis']['cost'], money)
        sheet.write(4, 0, _('Expenses'))
        sheet.write(4, 1, data['kpis']['expense'], money)
        sheet.write(5, 0, _('EBITDA'))
        sheet.write(5, 1, data['kpis']['ebitda'], money)
        sheet.write(6, 0, _('EBITDA Margin'))
        sheet.write(6, 1, data['kpis']['margin'] / 100.0, percent)

        headers = [
            _('Customer'), _('Brand'), _('Project'), _('Leader'),
            _('Income'), _('Costs'), _('Expenses'), _('EBITDA'), _('EBITDA Margin'),
        ]
        start = 8
        for col, label in enumerate(headers):
            sheet.write(start, col, label, header)

        row_idx = start + 1
        for row in data['detail_rows']:
            sheet.write(row_idx, 0, row['partner'])
            sheet.write(row_idx, 1, row['brand'])
            sheet.write(row_idx, 2, row['project'])
            sheet.write(row_idx, 3, row['leader'])
            sheet.write(row_idx, 4, row['income'], money)
            sheet.write(row_idx, 5, row['cost'], money)
            sheet.write(row_idx, 6, row['expense'], money)
            fmt = positive if row['ebitda'] >= 0 else money
            sheet.write(row_idx, 7, row['ebitda'], fmt)
            sheet.write(row_idx, 8, row['margin'] / 100.0, percent)
            row_idx += 1

        sheet.write(row_idx, 0, _('Total'), header)
        sheet.write(row_idx, 4, data['totals']['income'], money)
        sheet.write(row_idx, 5, data['totals']['cost'], money)
        sheet.write(row_idx, 6, data['totals']['expense'], money)
        sheet.write(row_idx, 7, data['totals']['ebitda'], money)
        sheet.write(row_idx, 8, data['totals']['margin'] / 100.0, percent)

        workbook.close()
        content = output.getvalue()
        filename = 'project_cost_dashboard_%s.xlsx' % (data['report']['id'],)
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(content),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'res_model': 'bo.analytic.project.report',
            'res_id': data['report']['id'],
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    @api.model
    def export_pdf(self, filters):
        data = self.get_dashboard_data(filters)
        report = self.env['bo.analytic.project.report'].browse(data['report']['id'])
        return self.env.ref(
            'bo_analytic_labor_cost.action_report_bo_analytic_project_dashboard'
        ).report_action(
            report,
            data={
                'filters': filters,
                'dashboard': data,
            },
        )
