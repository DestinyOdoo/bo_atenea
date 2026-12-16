# -*- coding: utf-8 -*-

from odoo import fields, models


class BoHiringBenefitPackage(models.Model):
    _name = 'bo.hiring.benefit.package'
    _description = 'Hiring Benefit Package'
    _order = 'name, id'

    name = fields.Char(string='Name', required=True, translate=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        index=True,
    )
    item_ids = fields.One2many(
        'bo.hiring.benefit.package.item',
        'package_id',
        string='Benefit items',
        copy=True,
    )
    item_count = fields.Integer(
        string='Items',
        compute='_compute_item_count',
    )

    def _compute_item_count(self):
        for package in self:
            package.item_count = len(package.item_ids)


class BoHiringBenefitPackageItem(models.Model):
    _name = 'bo.hiring.benefit.package.item'
    _description = 'Hiring Benefit Package Item'
    _order = 'sequence, id'

    package_id = fields.Many2one(
        'bo.hiring.benefit.package',
        string='Benefit package',
        required=True,
        ondelete='cascade',
        index=True,
    )
    name = fields.Char(string='Name', required=True, translate=True)
    description = fields.Text(string='Description', translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
