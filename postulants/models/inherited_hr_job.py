
from odoo import api, fields, models


class HrJob(models.Model):
    """Adds States Extra Values."""

    _inherit = "hr.job"

    state = fields.Selection([('recruit', 'Recruit'),('open', 'Open'),('pause', 'Pause'),('canceled', 'Canceled')], readonly=True, default='recruit')
    hr_reason_changed_id = fields.Many2one('hr.reason.changed',
                                           string="Reason Changed")


    def set_recruit(self):
        """Set the Job Position in Pause State."""
        return self.write({
            'state': 'recruit',
        })

    def set_open(self):
        """Set the Job Position in Pause State."""
        return self.write({
            'state': 'open',
        })

    def set_pause(self):
        """Set the Job Position in Pause State."""
        return self.write({
            'state': 'pause',
        })


    def set_cancel(self):
        """Set the Job Position in Cancel State."""
        return self.write({
            'state': 'canceled',
        })
