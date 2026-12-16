# -*- coding: utf-8 -*-

from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    jira_user_id = fields.Many2one(
        'bo.jira.user',
        string='Jira User',
        ondelete='set null',
    )
    jira_worklog_summary_id = fields.Many2one(
        'bo.jira.worklog.summary',
        string='Jira Worklog Summary',
        compute='_compute_jira_worklog_summary',
    )

    @api.depends('jira_user_id', 'name', 'work_email')
    def _compute_jira_worklog_summary(self):
        Summary = self.env['bo.jira.worklog.summary']
        for employee in self:
            summary = Summary.search([
                ('employee_id', '=', employee.id),
            ], limit=1)
            if not summary and employee.jira_user_id:
                summary = Summary.search([
                    ('jira_user_id', '=', employee.jira_user_id.id),
                ], limit=1)
            employee.jira_worklog_summary_id = summary.id if summary else False
