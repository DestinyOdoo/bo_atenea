# -*- coding: utf-8 -*-

from odoo import _, fields, models

from .bo_jira_api_client import BoJiraApiClient


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    jira_url = fields.Char(
        string='Jira URL',
        config_parameter='bo_jira_connector.jira_url',
        help='Example: https://your-company.atlassian.net',
    )
    jira_email = fields.Char(
        string='Jira Account Email',
        config_parameter='bo_jira_connector.jira_email',
    )
    jira_api_token = fields.Char(
        string='Jira API Token',
        config_parameter='bo_jira_connector.jira_api_token',
    )
    jira_api_timeout = fields.Integer(
        string='API Timeout (seconds)',
        default=60,
        config_parameter='bo_jira_connector.api_timeout',
    )

    def action_jira_test_connection(self):
        self.ensure_one()
        client = BoJiraApiClient(self.env)
        name = client.test_connection()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Jira Connection'),
                'message': _('Connected successfully as %s') % name,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_jira_sync_projects(self):
        self.ensure_one()
        result = self.env['bo.jira.project'].sync_from_jira()
        return self._sync_notification(_('Projects synced'), result, endpoint='projects')

    def action_jira_sync_users(self):
        self.ensure_one()
        result = self.env['bo.jira.user'].sync_from_jira()
        return self._sync_notification(_('Users synced'), result, endpoint='users')

    def action_jira_sync_worklogs_current_month(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        result = self.env['bo.jira.worklog.summary'].sync_worklogs_for_period(
            today.year,
            today.month,
        )
        return self._sync_notification(_('Worklogs synced'), result)

    def _last_api_log_hint(self, endpoint=None):
        domain = []
        if endpoint:
            domain = [
                '|',
                ('endpoint', '=', endpoint),
                ('endpoint', 'in', [endpoint, 'users_search_all', 'user_get']),
            ]
        log = self.env['bo.jira.api.log'].sudo().search(
            domain, limit=1, order='id desc',
        )
        if not log:
            return ''
        parts = [
            _('Last API log: %(endpoint)s HTTP %(status)s') % {
                'endpoint': log.endpoint,
                'status': log.http_status,
            }
        ]
        if log.error_message:
            parts.append(log.error_message[:200])
        elif log.request_summary:
            parts.append(log.request_summary[:200])
        return ' | '.join(parts)

    def _sync_notification(self, title, result, endpoint=None):
        message = _(
            'Total: %(total)s | Created: %(created)s | Updated: %(updated)s | '
            'Linked: %(linked)s | Skipped: %(skipped)s | Merged: %(merged)s'
        ) % {
            'total': result.get('total', result.get('users', 0)),
            'created': result.get('created', result.get('lines_created', 0)),
            'updated': result.get('updated', result.get('lines_updated', 0)),
            'linked': result.get('linked', 0),
            'skipped': result.get('skipped', 0),
            'merged': result.get('merged', 0),
        }
        notif_type = 'success'
        if 'year' in result:
            message = _(
                'Period %(month)s/%(year)s — Users: %(users)s | '
                'Lines created: %(created)s | Updated: %(updated)s'
            ) % {
                'year': result['year'],
                'month': result['month'],
                'users': result.get('users', 0),
                'created': result.get('lines_created', 0),
                'updated': result.get('lines_updated', 0),
            }
        elif not result.get('total', result.get('users', 0)):
            notif_type = 'warning'
            hint = self._last_api_log_hint(endpoint=endpoint)
            message = _(
                '%(stats)s. No records were returned from Jira. '
                'Check: URL must be https://xxx.atlassian.net (no /jira paths), '
                'API token user needs Browse projects / Browse users, '
                'and review Jira API Logs. %(hint)s'
            ) % {
                'stats': message,
                'hint': hint or '',
            }
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': notif_type,
                'sticky': notif_type == 'warning',
            },
        }
