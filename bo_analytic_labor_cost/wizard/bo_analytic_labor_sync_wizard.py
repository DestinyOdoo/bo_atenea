# -*- coding: utf-8 -*-

from odoo import _, fields, models


class BoAnalyticLaborSyncWizard(models.TransientModel):
    _name = 'bo.analytic.labor.sync.wizard'
    _description = 'Recalculate Labor Costs by Period'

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
    sync_worklogs = fields.Boolean(
        string='Sync Worklogs First',
        default=False,
        help='If enabled, worklogs will be synchronized before recalculating costs.',
    )

    def action_sync(self):
        self.ensure_one()
        month_int = int(self.month)
        if self.sync_worklogs:
            self.env['bo.jira.worklog.summary'].sync_worklogs_for_period(
                self.year,
                month_int,
            )
        result = self.env['bo.analytic.labor.cost'].sync_cost_lines_for_period(
            self.year,
            month_int,
        )
        skip_details = ''
        if result.get('skip_reasons'):
            skip_details = ' | ' + ', '.join(
                '%s: %s' % (reason, count)
                for reason, count in result['skip_reasons'].items()
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Labor costs recalculated'),
                'message': _(
                    'Period %(month)s/%(year)s — Worklogs: %(total)s | '
                    'Created: %(created)s | Updated: %(updated)s | '
                    'Skipped: %(skipped)s%(skip_details)s'
                ) % {
                    'month': self.month,
                    'year': self.year,
                    'total': result.get('total_worklogs', 0),
                    'created': result.get('created', 0),
                    'updated': result.get('updated', 0),
                    'skipped': result.get('skipped', 0),
                    'skip_details': skip_details,
                },
                'type': 'success',
                'sticky': False,
            },
        }
