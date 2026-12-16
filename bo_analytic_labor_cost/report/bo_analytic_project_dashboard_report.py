# -*- coding: utf-8 -*-

from odoo import models


class ReportBoAnalyticProjectDashboard(models.AbstractModel):
    _name = 'report.bo_analytic_labor_cost.project_cost_dashboard'
    _description = 'Project Cost Control Panel PDF'

    def _get_report_values(self, docids, data=None):
        data = data or {}
        dashboard = data.get('dashboard')
        if not dashboard and docids:
            filters = {'report_id': docids[0]}
            dashboard = self.env['bo.analytic.project.dashboard'].get_dashboard_data(
                filters,
            )
        docs = self.env['bo.analytic.project.report'].browse(
            dashboard['report']['id'] if dashboard else docids
        )
        return {
            'doc_ids': docs.ids,
            'doc_model': 'bo.analytic.project.report',
            'docs': docs,
            'dashboard': dashboard or {},
            'data': data,
        }
