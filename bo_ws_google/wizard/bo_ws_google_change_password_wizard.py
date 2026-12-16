# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class BoWsGoogleChangePasswordWizard(models.TransientModel):
    _name = 'bo.ws.google.change.password.wizard'
    _description = 'Asistente para Cambiar Contraseña de Gmail'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
    )
    new_password = fields.Char(string='Nueva Contraseña', required=True)
    require_password_change = fields.Boolean(
        string='Exigir cambio de contraseña en próximo inicio',
        default=True,
    )

    def action_apply_new_password(self):
        self.ensure_one()
        employee = self.employee_id
        if not employee.gmail_user_id:
            raise UserError(_('El empleado no está conectado a Google Workspace.'))

        from ..models.bo_ws_google_api_client import BoWsGoogleApiClient
        BoWsGoogleApiClient(self.env).update_password(
            employee,
            self.new_password,
            self.require_password_change,
        )
        return {'type': 'ir.actions.act_window_close'}
