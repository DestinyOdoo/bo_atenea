# -*- coding: utf-8 -*-

from odoo import fields, models


class ResPartnerPaymentPlatform(models.Model):
    _name = 'res.partner.payment.platform'
    _description = 'Partner Payment Platform'
    _order = 'id'

    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        required=True,
        ondelete='cascade',
        index=True,
    )
    platform_id = fields.Many2one(
        'supplier.payment.platform',
        string='Platform Name',
        required=True,
        ondelete='restrict',
    )
    payment_reference = fields.Char(
        string='Payment Reference',
        required=True,
        help='Email, phone number or other reference used for payments.',
    )
    additional_data = fields.Text(string='Additional Data')
    company_id = fields.Many2one(
        related='partner_id.company_id',
        store=True,
        readonly=True,
    )
