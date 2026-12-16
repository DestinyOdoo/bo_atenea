# -*- coding: utf-8 -*-

from odoo import fields, models


class SupplierPaymentPlatform(models.Model):
    _name = 'supplier.payment.platform'
    _description = 'Supplier Payment Platform'
    _order = 'name'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(string='Code', required=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            'supplier_payment_platform_code_uniq',
            'unique(code)',
            'The payment platform code must be unique.',
        ),
    ]
