# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class BoHiringInterviewWizard(models.TransientModel):
    _name = 'bo.hiring.interview.wizard'
    _description = 'Schedule Hiring Interview'

    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True,
    )
    start = fields.Datetime(
        string='Start',
        required=True,
        default=lambda self: fields.Datetime.now(),
    )
    duration = fields.Float(
        string='Duration',
        required=True,
        default=1.0,
    )
    user_ids = fields.Many2many(
        'res.users',
        'bo_hiring_interview_wizard_user_rel',
        'wizard_id',
        'user_id',
        string='Invite users',
        domain="[('share', '=', False), ('active', '=', True)]",
        help='Internal users invited with the applicant. One email is sent to the '
             'applicant and these users together.',
    )

    def action_schedule(self):
        self.ensure_one()
        if not self.applicant_id:
            raise UserError(_('Select the applicant.'))
        self.applicant_id.action_bo_hiring_create_interview(
            self.start,
            self.duration,
            extra_users=self.user_ids,
        )
        return {'type': 'ir.actions.act_window_close'}
