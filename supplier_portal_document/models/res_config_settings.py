# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    supplier_document_review_notify_user_id = fields.Many2one(
        'res.users',
        string='Supplier Review Notification User',
        help='User notified by email when a supplier submits documentation for review.',
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        user_id = self.env['ir.config_parameter'].sudo().get_param(
            'supplier_portal_document.review_notify_user_id',
        )
        res['supplier_document_review_notify_user_id'] = (
            int(user_id) if user_id else False
        )
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'supplier_portal_document.review_notify_user_id',
            self.supplier_document_review_notify_user_id.id or '',
        )
