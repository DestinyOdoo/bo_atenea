# -*- coding: utf-8 -*-

from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    projected_payment_date = fields.Date(
        string='Fecha proyectada de pago',
        copy=False,
        tracking=True,
        help='Manual projected date when this vendor bill / fee account is expected to be paid.',
    )
