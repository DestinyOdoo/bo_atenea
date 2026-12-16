# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoJiraApiLog(models.Model):
    _name = 'bo.jira.api.log'
    _description = 'Jira API Request Log'
    _order = 'create_date desc, id desc'

    endpoint = fields.Selection(
        selection=[
            ('connection_test', 'Connection Test'),
            ('projects', 'Projects'),
            ('users', 'Users'),
            ('users_search_all', 'Users Search All'),
            ('user_get', 'User Get'),
            ('user_email', 'User Email'),
            ('user_email_bulk', 'User Email Bulk'),
            ('worklog_search', 'Worklog Search'),
            ('worklog_issue', 'Issue Worklog'),
        ],
        string='Endpoint',
        required=True,
        index=True,
    )
    http_status = fields.Integer(string='HTTP Status', required=True, index=True)
    success = fields.Boolean(compute='_compute_success', store=True)
    request_summary = fields.Text(string='Request')
    response_summary = fields.Text(string='Response')
    error_message = fields.Char(string='Error')

    @api.depends('http_status')
    def _compute_success(self):
        for record in self:
            record.success = record.http_status > 0 and record.http_status < 400
