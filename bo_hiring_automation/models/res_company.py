# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    bo_hiring_legal_representative_id = fields.Many2one(
        'res.partner',
        string='Hiring Legal Representative',
        help='Contact used as legal representative on Destiny hiring contracts.',
    )
    bo_hiring_interview_feedback_user_ids = fields.Many2many(
        'res.users',
        'res_company_bo_hiring_interview_feedback_user_rel',
        'company_id',
        'user_id',
        string='Interview feedback notify users',
        domain="[('share', '=', False), ('active', '=', True)]",
        help='Internal users notified when interview feedback is added on an applicant. '
             'The author of the feedback is excluded from the recipients.',
    )
