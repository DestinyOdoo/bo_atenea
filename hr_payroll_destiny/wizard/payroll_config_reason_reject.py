
from odoo import api, fields, models


class PayrollConfigReasonReject(models.TransientModel):
    _name = 'payroll.config.reason.reject'
    _description = 'Payroll Config Reason Reject'

    reason_reject = fields.Char()


    def confirm(self):
        """Reject Payroll Config."""
        active_id = self.env.context.get('active_id')
        payroll_config_id = self.env['hr.payroll.config'].browse(active_id)
        payroll_config_id.write({
            'reason_reject': self.reason_reject,
            'state': 'reject'})
