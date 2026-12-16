# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BoHiringSendOnboardingWizard(models.TransientModel):
    _name = 'bo.hiring.send.onboarding.wizard'
    _description = 'Send Hiring Onboarding Pack'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
    )
    package_id = fields.Many2one(
        'bo.hiring.onboarding.package',
        string='Onboarding package',
        required=True,
        help='Documents (attachments and signature items) included in this send.',
    )
    meeting_datetime = fields.Datetime(
        string='Onboarding meeting',
        required=True,
        default=lambda self: fields.Datetime.now(),
    )
    meeting_link = fields.Char(
        string='Meeting link',
        required=True,
        help='URL of the onboarding meeting (Meet, Teams, Zoom, etc.).',
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        applicant_id = values.get('applicant_id') or self.env.context.get(
            'default_applicant_id',
        )
        applicant = self.env['hr.applicant'].browse(applicant_id).exists()
        if applicant:
            if not values.get('package_id') and applicant.bo_hiring_onboarding_package_id:
                values['package_id'] = applicant.bo_hiring_onboarding_package_id.id
            if (
                not values.get('meeting_datetime')
                and applicant.bo_hiring_onboarding_meeting_datetime
            ):
                values['meeting_datetime'] = applicant.bo_hiring_onboarding_meeting_datetime
            if not values.get('meeting_link') and applicant.bo_hiring_onboarding_meeting_link:
                values['meeting_link'] = applicant.bo_hiring_onboarding_meeting_link
        return values

    def action_send(self):
        self.ensure_one()
        if not self.applicant_id:
            raise UserError(_('Select the applicant.'))
        if not self.package_id:
            raise UserError(_('Select an onboarding package.'))
        if not self.meeting_link:
            raise UserError(_('Enter the onboarding meeting link.'))
        if not self.meeting_datetime:
            raise UserError(_('Enter the onboarding meeting date and time.'))
        self.applicant_id._bo_hiring_send_onboarding_pack(
            package=self.package_id,
            meeting_datetime=self.meeting_datetime,
            meeting_link=self.meeting_link,
        )
        return {'type': 'ir.actions.act_window_close'}
