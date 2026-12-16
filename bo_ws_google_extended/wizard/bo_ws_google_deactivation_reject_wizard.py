# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class BoWsGoogleDeactivationRejectWizard(models.TransientModel):
    _name = 'bo.ws.google.deactivation.reject.wizard'
    _description = 'Asistente para rechazar solicitud de baja Gmail'

    request_id = fields.Many2one(
        'bo.ws.google.deactivation.request',
        string='Solicitud',
        required=True,
        readonly=True,
    )
    employee_id = fields.Many2one(
        related='request_id.employee_id',
        readonly=True,
    )
    rejection_reason = fields.Text(
        string='Motivo del rechazo',
        required=True,
    )

    def action_confirm_reject(self):
        self.ensure_one()
        if not self.rejection_reason.strip():
            raise UserError(_('Debe indicar el motivo del rechazo.'))
        return self.request_id._apply_reject(self.rejection_reason.strip())
