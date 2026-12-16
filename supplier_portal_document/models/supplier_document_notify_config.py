# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class SupplierDocumentNotifyConfig(models.TransientModel):
    _name = 'supplier.document.notify.config'
    _description = 'Supplier Document Review Notification Config'

    user_ids = fields.Many2many(
        'res.users',
        'supplier_doc_notify_config_users_rel',
        'config_id',
        'user_id',
        string='Usuarios a notificar',
        domain="[('share', '=', False)]",
        help='Usuarios internos que reciben correo cuando un proveedor '
             'envía su documentación a revisión. El envío queda en el chatter '
             'del contacto.',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        user_ids = self.env['res.config.settings']._get_review_notify_user_ids_from_params()
        res['user_ids'] = [(6, 0, user_ids)]
        return res

    def action_save(self):
        self.ensure_one()
        self.env['ir.config_parameter'].sudo().set_param(
            'supplier_portal_document.review_notify_user_ids',
            ','.join(str(uid) for uid in self.user_ids.ids),
        )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Guardado'),
                'message': _(
                    'Usuarios de notificación actualizados correctamente.'
                ),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
