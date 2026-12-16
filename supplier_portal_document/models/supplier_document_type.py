# -*- coding: utf-8 -*-

from odoo import fields, models


class SupplierDocumentType(models.Model):
    _name = 'supplier.document.type'
    _description = 'Supplier Required Document Type'
    _order = 'sequence, name'

    name = fields.Char(
        string='Document Name',
        required=True,
        translate=True,
    )
    sequence = fields.Integer(default=10)
    required = fields.Boolean(
        string='Required',
        default=True,
    )
    description = fields.Text(
        string='Instructions',
        translate=True,
        help='Instructions shown to the supplier in the portal.',
    )
    active = fields.Boolean(default=True)
