# -*- coding: utf-8 -*-

from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    brand_ids = fields.One2many(
        'res.partner.brand',
        'partner_id',
        string='Brands',
    )
