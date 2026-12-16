# -*- coding: utf-8 -*-

from odoo import fields, models


class BoHiringOnboardingPackage(models.Model):
    _name = 'bo.hiring.onboarding.package'
    _description = 'Hiring Onboarding Package'
    _order = 'name, id'

    name = fields.Char(string='Name', required=True, translate=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        index=True,
    )
    document_ids = fields.Many2many(
        'bo.hiring.onboarding.document',
        'bo_hiring_onboarding_package_document_rel',
        'package_id',
        'document_id',
        string='Documents',
        help='Attachments and signature documents included when this pack is sent.',
    )
    document_count = fields.Integer(
        string='Documents',
        compute='_compute_document_count',
    )

    def _compute_document_count(self):
        for package in self:
            package.document_count = len(package.document_ids)

    def _documents_for_send(self):
        """Active documents of this package, ordered like the catalog."""
        self.ensure_one()
        return self.document_ids.filtered('active').sorted(
            key=lambda document: (document.sequence, document.id),
        )
