# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class BoWsGoogleDeactivationRequestWizard(models.TransientModel):
    _name = 'bo.ws.google.deactivation.request.wizard'
    _description = 'Asistente solicitud de baja Gmail'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
    )
    work_email = fields.Char(
        related='employee_id.work_email',
        readonly=True,
    )
    ws_google_personal_email = fields.Char(
        related='employee_id.ws_google_personal_email',
        readonly=True,
    )
    deactivation_action = fields.Selection(
        [
            ('suspend', 'Suspender cuenta'),
            ('suspend_backup', 'Suspender y respaldar datos'),
            ('suspend_backup_delete', 'Respaldar, inactivar y archivar'),
        ],
        string='Acción al aprobar',
        required=True,
        default='suspend_backup',
        ondelete={
            'suspend': 'set default',
            'suspend_backup': 'set default',
            'suspend_backup_delete': 'set default',
        },
    )
    lock_password_on_submit = fields.Boolean(
        string='Bloquear contraseña al enviar',
        default=lambda self: self.env['ir.config_parameter'].sudo().get_param(
            'bo_ws_google_extended.lock_password_on_submit', 'True'
        ) == 'True',
    )
    approver_id = fields.Many2one(
        'res.users',
        string='Aprobador',
        domain="[('share', '=', False)]",
    )
    request_notes = fields.Text(string='Notas / motivo')

    def action_create_request(self):
        self.ensure_one()
        employee = self.employee_id
        if not employee.gmail_user_id or employee.gmail_status != 'active':
            raise UserError(_('El empleado no tiene una cuenta Gmail activa.'))
        if not employee.ws_google_personal_email:
            raise UserError(_(
                'Configure el correo personal del empleado (campo Correo privado).'
            ))

        approver = self.approver_id
        if not approver:
            approver_id = self.env['ir.config_parameter'].sudo().get_param(
                'bo_ws_google_extended.default_approver_user_id'
            )
            if approver_id and approver_id.isdigit():
                approver = self.env['res.users'].browse(int(approver_id)).exists()
        if not approver:
            raise UserError(_('Debe indicar un aprobador para la solicitud.'))

        request = self.env['bo.ws.google.deactivation.request'].create({
            'employee_id': employee.id,
            'deactivation_action': self.deactivation_action,
            'lock_password_on_submit': self.lock_password_on_submit,
            'approver_id': approver.id,
            'request_notes': self.request_notes,
        })
        request.action_submit()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Solicitud de baja Gmail'),
            'res_model': 'bo.ws.google.deactivation.request',
            'view_mode': 'form',
            'res_id': request.id,
            'target': 'current',
        }
