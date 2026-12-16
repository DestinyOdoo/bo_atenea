# -*- coding: utf-8 -*-

from odoo import fields, models


class BoJiraWorklogLine(models.Model):
    _name = 'bo.jira.worklog.line'
    _description = 'Jira Worklog Line (Monthly Hours by Project)'
    _order = 'year desc, month desc, jira_project_id'

    summary_id = fields.Many2one(
        'bo.jira.worklog.summary',
        string='User Summary',
        required=True,
        ondelete='cascade',
        index=True,
    )
    jira_user_id = fields.Many2one(
        related='summary_id.jira_user_id',
        string='Jira User',
        store=True,
        readonly=True,
        index=True,
    )
    jira_user_email = fields.Char(
        related='jira_user_id.email',
        string='Jira User Email',
        store=True,
        readonly=True,
    )
    employee_id = fields.Many2one(
        related='summary_id.employee_id',
        store=True,
        readonly=True,
    )
    year = fields.Integer(required=True, index=True)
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
    )
    jira_project_id = fields.Many2one(
        'bo.jira.project',
        string='Jira Project',
        required=True,
        ondelete='restrict',
        index=True,
    )
    odoo_project_id = fields.Many2one(
        related='jira_project_id.odoo_project_id',
        store=True,
        readonly=True,
        string='Odoo Project',
    )
    hours = fields.Float(
        string='Hours',
        digits=(16, 2),
        required=True,
    )
    period_display = fields.Char(
        string='Period',
        compute='_compute_period_display',
    )

    _sql_constraints = [
        (
            'summary_period_project_unique',
            'unique(summary_id, year, month, jira_project_id)',
            'Hours for this user/period/project already exist.',
        ),
    ]

    def _compute_period_display(self):
        month_names = dict(self._fields['month'].selection)
        for record in self:
            record.period_display = '%s/%s' % (
                month_names.get(record.month, record.month),
                record.year,
            )
