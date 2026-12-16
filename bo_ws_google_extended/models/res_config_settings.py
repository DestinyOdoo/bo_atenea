# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ws_google_mail_template_account_created_id = fields.Many2one(
        'mail.template',
        string='Plantilla: cuenta Gmail creada',
        domain="[('model', '=', 'hr.employee')]",
    )
    ws_google_mail_template_group_assigned_id = fields.Many2one(
        'mail.template',
        string='Plantilla: asociación a grupo',
        domain="[('model', '=', 'hr.employee')]",
    )
    ws_google_mail_template_deactivation_request_id = fields.Many2one(
        'mail.template',
        string='Plantilla: solicitud de baja',
        domain="[('model', '=', 'bo.ws.google.deactivation.request')]",
    )
    ws_google_mail_template_deactivation_approved_id = fields.Many2one(
        'mail.template',
        string='Plantilla: baja aprobada',
        domain="[('model', '=', 'bo.ws.google.deactivation.request')]",
    )
    ws_google_mail_template_deactivation_rejected_id = fields.Many2one(
        'mail.template',
        string='Plantilla: baja rechazada',
        domain="[('model', '=', 'bo.ws.google.deactivation.request')]",
    )
    ws_google_lock_password_on_submit = fields.Boolean(
        string='Bloquear contraseña al enviar solicitud de baja',
    )
    ws_google_default_approver_user_id = fields.Many2one(
        'res.users',
        string='Aprobador predeterminado',
        domain="[('share', '=', False)]",
    )

    _TEMPLATE_FIELDS = {
        'ws_google_mail_template_account_created_id': (
            'bo_ws_google_extended.mail_template_account_created_id',
            'bo_ws_google_extended.mail_template_gmail_account_created',
        ),
        'ws_google_mail_template_group_assigned_id': (
            'bo_ws_google_extended.mail_template_group_assigned_id',
            'bo_ws_google_extended.mail_template_gmail_group_assigned',
        ),
        'ws_google_mail_template_deactivation_request_id': (
            'bo_ws_google_extended.mail_template_deactivation_request_id',
            'bo_ws_google_extended.mail_template_gmail_deactivation_request',
        ),
        'ws_google_mail_template_deactivation_approved_id': (
            'bo_ws_google_extended.mail_template_deactivation_approved_id',
            'bo_ws_google_extended.mail_template_gmail_deactivation_approved',
        ),
        'ws_google_mail_template_deactivation_rejected_id': (
            'bo_ws_google_extended.mail_template_deactivation_rejected_id',
            'bo_ws_google_extended.mail_template_gmail_deactivation_rejected',
        ),
    }

    @api.model
    def _template_from_param(self, param_key, xml_id):
        params = self.env['ir.config_parameter'].sudo()
        template_id = params.get_param(param_key)
        template = self.env['mail.template']
        if template_id and template_id.isdigit():
            template = template.browse(int(template_id)).exists()
        if not template:
            template = self.env.ref(xml_id, raise_if_not_found=False)
        return template.id if template else False

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        for field, (param_key, xml_id) in self._TEMPLATE_FIELDS.items():
            res[field] = self._template_from_param(param_key, xml_id)
        approver_id = params.get_param('bo_ws_google_extended.default_approver_user_id')
        res['ws_google_default_approver_user_id'] = (
            int(approver_id) if approver_id and approver_id.isdigit() else False
        )
        res['ws_google_lock_password_on_submit'] = (
            params.get_param('bo_ws_google_extended.lock_password_on_submit', 'True') == 'True'
        )
        return res

    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        for field, (param_key, _xml_id) in self._TEMPLATE_FIELDS.items():
            params.set_param(param_key, str(getattr(self, field).id or ''))
        params.set_param(
            'bo_ws_google_extended.default_approver_user_id',
            str(self.ws_google_default_approver_user_id.id or ''),
        )
        params.set_param(
            'bo_ws_google_extended.lock_password_on_submit',
            'True' if self.ws_google_lock_password_on_submit else 'False',
        )

    def action_open_ws_google_mail_templates(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Plantillas Google Workspace',
            'res_model': 'mail.template',
            'view_mode': 'tree,form',
            'domain': [
                '|',
                ('model', '=', 'hr.employee'),
                ('model', '=', 'bo.ws.google.deactivation.request'),
            ],
        }
