# -*- coding: utf-8 -*-

from odoo import models, fields, api


class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'
    
    is_payroll_account = fields.Boolean(
        string='Cuenta para Pagos de Nómina',
        default=False,
        help='Marque esta opción si esta cuenta bancaria puede ser utilizada para generar archivos de pago de nómina'
    )