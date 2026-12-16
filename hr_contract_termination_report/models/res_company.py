# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    payroll_director_id = fields.Many2one(
        'res.partner', 'Payroll Director')
    termination_sign_notify_emails = fields.Text(
        string='Emails notificación firma terminación',
        help='Correos que reciben un aviso cuando el empleado firma un '
             'documento de terminación de contrato o liquidación. '
             'Separe varios correos con coma, punto y coma o un correo por línea.',
    )
