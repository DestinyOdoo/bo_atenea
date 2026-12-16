# -*- coding: utf-8 -*-

from odoo import fields, models


class ResPartnerBrand(models.Model):
    _name = 'res.partner.brand'
    _description = 'Partner Brand'
    _order = 'name, id'

    name = fields.Char(string='Brand', required=True, index=True)
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        ondelete='cascade',
        index=True,
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            'partner_brand_name_uniq',
            'unique(partner_id, name)',
            'The brand name must be unique per customer.',
        ),
    ]
