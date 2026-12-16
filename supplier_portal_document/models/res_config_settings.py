# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    supplier_document_review_notify_user_ids = fields.Many2many(
        'res.users',
        string='Supplier Review Notification Users',
        help='Internal users notified by email when a supplier submits '
             'documentation for review. The email is also logged on the '
             'supplier contact chatter.',
        domain="[('share', '=', False)]",
    )

    @api.model
    def _get_review_notify_user_ids_from_params(self):
        params = self.env['ir.config_parameter'].sudo()
        ids_str = params.get_param(
            'supplier_portal_document.review_notify_user_ids', '',
        )
        if not ids_str:
            # Compatibilidad con la config antigua (un solo usuario).
            old = params.get_param(
                'supplier_portal_document.review_notify_user_id', '',
            )
            if old and str(old).isdigit():
                ids_str = str(old)
        return [
            int(uid) for uid in ids_str.split(',')
            if uid.strip().isdigit()
        ]

    @api.model
    def get_values(self):
        res = super().get_values()
        user_ids = self._get_review_notify_user_ids_from_params()
        res['supplier_document_review_notify_user_ids'] = [(6, 0, user_ids)]
        return res

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'supplier_portal_document.review_notify_user_ids',
            ','.join(
                str(uid) for uid in self.supplier_document_review_notify_user_ids.ids
            ),
        )
