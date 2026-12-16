# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    termination_sign_notify_emails = fields.Text(
        related='company_id.termination_sign_notify_emails',
        readonly=False,
        string='Emails notificación firma terminación',
        help='Correos que reciben un aviso cuando el empleado firma un '
             'documento de terminación de contrato o liquidación. '
             'Separe varios correos con coma, punto y coma o un correo por línea.',
    )
