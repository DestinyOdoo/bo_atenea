# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class BoJiraWorklogSummary(models.Model):
    _name = 'bo.jira.worklog.summary'
    _description = 'Jira Worklog Summary by User'
    _order = 'display_name'

    jira_user_id = fields.Many2one(
        'bo.jira.user',
        string='Jira User',
        required=True,
        ondelete='cascade',
        index=True,
    )
    display_name = fields.Char(
        related='jira_user_id.display_name',
        store=True,
    )
    employee_id = fields.Many2one(
        related='jira_user_id.employee_id',
        store=True,
        readonly=True,
    )
    line_ids = fields.One2many(
        'bo.jira.worklog.line',
        'summary_id',
        string='Monthly Hours by Project',
    )
    total_hours = fields.Float(
        string='Total Hours',
        compute='_compute_totals',
        store=True,
        digits=(16, 2),
    )
    line_count = fields.Integer(
        compute='_compute_totals',
        store=True,
    )

    _sql_constraints = [
        (
            'jira_user_unique',
            'unique(jira_user_id)',
            'Each Jira user can only have one worklog summary record.',
        ),
    ]

    @api.depends('line_ids', 'line_ids.hours')
    def _compute_totals(self):
        for record in self:
            record.total_hours = sum(record.line_ids.mapped('hours'))
            record.line_count = len(record.line_ids)

    @api.model
    def _get_or_create_for_user(self, jira_user):
        summary = self.search([('jira_user_id', '=', jira_user.id)], limit=1)
        if not summary:
            summary = self.create({'jira_user_id': jira_user.id})
        return summary

    @api.model
    def sync_worklogs_for_period(self, year, month):
        from .bo_jira_api_client import BoJiraApiClient

        client = BoJiraApiClient(self.env)
        aggregated, authors = client.fetch_worklogs_for_period(year, month)

        JiraUser = self.env['bo.jira.user']
        JiraProject = self.env['bo.jira.project']
        WorklogLine = self.env['bo.jira.worklog.line']

        lines_created = lines_updated = 0
        users_touched = set()

        for (account_id, project_key), hours in aggregated.items():
            author = authors.get(account_id) or {
                'accountId': account_id,
                'displayName': account_id,
            }
            jira_user = JiraUser._get_or_create_from_jira_author(author)
            if not jira_user:
                continue
            jira_project = JiraProject.search([('jira_key', '=', project_key)], limit=1)
            if not jira_project:
                odoo_project = JiraProject._match_odoo_project(project_key)
                jira_project = JiraProject.create({
                    'name': project_key,
                    'jira_key': project_key,
                    'jira_id': project_key,
                    'odoo_project_id': odoo_project.id if odoo_project else False,
                })
            elif not jira_project.odoo_project_id:
                jira_project._link_odoo_project_by_name()

            summary = self._get_or_create_for_user(jira_user)
            users_touched.add(summary.id)

            line = WorklogLine.search([
                ('summary_id', '=', summary.id),
                ('year', '=', year),
                ('month', '=', str(month)),
                ('jira_project_id', '=', jira_project.id),
            ], limit=1)
            vals = {
                'summary_id': summary.id,
                'year': year,
                'month': str(month),
                'jira_project_id': jira_project.id,
                'hours': round(hours, 2),
            }
            if line:
                line.write(vals)
                lines_updated += 1
            else:
                WorklogLine.create(vals)
                lines_created += 1

        return {
            'users': len(users_touched),
            'lines_created': lines_created,
            'lines_updated': lines_updated,
            'year': year,
            'month': month,
        }

    @api.model
    def cron_sync_current_month_worklogs(self):
        today = fields.Date.context_today(self)
        return self.sync_worklogs_for_period(today.year, today.month)
