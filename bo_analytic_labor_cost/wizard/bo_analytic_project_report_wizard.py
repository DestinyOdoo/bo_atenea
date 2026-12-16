# -*- coding: utf-8 -*-

from odoo import _, fields, models


class BoAnalyticProjectReportWizard(models.TransientModel):
    _name = 'bo.analytic.project.report.wizard'
    _description = 'Generate Analytic Project Report'

    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    use_full_history = fields.Boolean(
        string='Full History',
        default=False,
        help='If enabled, includes all analytic and labor cost lines, and '
             'contract cost projections for every month when contracts '
             '(open or closed) were active by their start/end dates.',
    )

    def action_generate(self):
        self.ensure_one()
        date_from = False if self.use_full_history else self.date_from
        date_to = False if self.use_full_history else self.date_to
        report = self.env['bo.analytic.project.report'].create_report(
            date_from=date_from,
            date_to=date_to,
        )
        if not report.line_ids:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No data'),
                    'message': _(
                        'No analytic or labor cost lines were found for the '
                        'selected criteria.'
                    ),
                    'type': 'warning',
                    'sticky': False,
                },
            }
        return report.action_open_form()
