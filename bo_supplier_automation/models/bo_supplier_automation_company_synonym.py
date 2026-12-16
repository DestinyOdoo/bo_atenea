# -*- coding: utf-8 -*-

from odoo import fields, models


class BoSupplierAutomationCompanySynonym(models.Model):
    _name = 'bo.supplier.automation.company.synonym'
    _description = 'Company NIT Synonym'
    _order = 'name'

    name = fields.Char(
        string='Synonym Name',
        required=True,
        help='Alternative company name as it may appear on supplier documents.',
    )
    vat = fields.Char(
        string='NIT / Tax ID',
        required=True,
        help='Tax identification number used for routing incoming documents.',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        ondelete='cascade',
    )
    active = fields.Boolean(default=True)
