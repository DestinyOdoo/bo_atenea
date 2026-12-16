
from odoo import fields, models, api


class HrLeave(models.Model):
    _inherit = "hr.leave"

    novelty_ref = fields.Char(
        'Novelty Reference',
        copy=False, readonly=True)
    is_eps = fields.Boolean(string='EPS')
    is_arl = fields.Boolean(string='ARL')

    @api.depends('date_from', 'date_to', 'resource_calendar_id', 'holiday_status_id.request_unit')
    def _compute_duration(self):
        for holiday in self:
            #Only recalculates if it is not being created manually.
            if self.env.context.get('manual_duration'):
                continue
            days, hours = holiday._get_duration()
            holiday.number_of_hours = hours
            holiday.number_of_days = days
