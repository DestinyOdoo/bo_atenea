# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class BoJiraSyncWorklogWizard(models.TransientModel):
    _name = 'bo.jira.sync.worklog.wizard'
    _description = 'Sync Jira Worklogs by Period'

    year = fields.Integer(
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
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
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Ready'),
            ('done', 'Completed'),
            ('error', 'Error'),
        ],
        default='draft',
        readonly=True,
    )
    result_message = fields.Text(
        string='Result',
        readonly=True,
    )
    users_count = fields.Integer(readonly=True)
    lines_created = fields.Integer(readonly=True)
    lines_updated = fields.Integer(readonly=True)

    def _reload_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sync Worklogs by Period'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')], # force reload
            'target': 'new',
            'context': dict(self.env.context),
        }

    def action_sync(self):
        self.ensure_one()
        month_label = dict(self._fields['month'].selection).get(
            self.month, self.month,
        )
        try:
            result = self.env['bo.jira.worklog.summary'].sync_worklogs_for_period(
                self.year,
                int(self.month),
            )
            users = result.get('users', 0)
            created = result.get('lines_created', 0)
            updated = result.get('lines_updated', 0)
            message = _(
                'Sync finished for %(month)s/%(year)s.\n'
                'Users: %(users)s | Lines created: %(created)s | '
                'Lines updated: %(updated)s'
            ) % {
                'month': month_label,
                'year': self.year,
                'users': users,
                'created': created,
                'updated': updated,
            }
            self.write({
                'state': 'done',
                'result_message': message,
                'users_count': users,
                'lines_created': created,
                'lines_updated': updated,
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Worklogs synced'),
                    'message': message,
                    'type': 'success',
                    'sticky': True,
                    'next': self._reload_wizard(),
                },
            }
        except UserError as err:
            self.write({
                'state': 'error',
                'result_message': str(err),
                'users_count': 0,
                'lines_created': 0,
                'lines_updated': 0,
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Sync failed'),
                    'message': str(err),
                    'type': 'danger',
                    'sticky': True,
                    'next': self._reload_wizard(),
                },
            }
        except Exception as err:
            self.write({
                'state': 'error',
                'result_message': str(err),
                'users_count': 0,
                'lines_created': 0,
                'lines_updated': 0,
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Sync failed'),
                    'message': str(err),
                    'type': 'danger',
                    'sticky': True,
                    'next': self._reload_wizard(),
                },
            }

    def action_sync_again(self):
        self.ensure_one()
        self.write({
            'state': 'draft',
            'result_message': False,
            'users_count': 0,
            'lines_created': 0,
            'lines_updated': 0,
        })
        return self._reload_wizard()

    def action_view_worklogs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'bo_jira_connector.action_bo_jira_worklog_line'
        )
        action['domain'] = [
            ('year', '=', self.year),
            ('month', '=', self.month),
        ]
        action['context'] = {
            'search_default_year': self.year,
            'search_default_month': self.month,
        }
        return action
