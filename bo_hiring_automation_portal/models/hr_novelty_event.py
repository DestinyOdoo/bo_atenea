# -*- coding: utf-8 -*-

from odoo import fields, models


class HrNoveltyEvent(models.Model):
    _inherit = 'hr.novelty.event'

    portal_allowed_user_ids = fields.Many2many(
        comodel_name='res.users',
        relation='hr_novelty_event_hiring_portal_user_rel',
        column1='event_id',
        column2='user_id',
        string='Allowed Users',
        domain="[('active', '=', True), ('share', '=', True)]",
        help='Portal users who can submit hiring requests for this recruitment '
             'event. They also need the Hiring Request Portal / Portal Requester '
             'group. An employee record is not required.',
    )
