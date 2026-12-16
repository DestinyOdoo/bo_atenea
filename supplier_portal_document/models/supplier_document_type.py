# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.osv import expression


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
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        index=True,
        help='Leave empty so this document applies to all companies. '
             'If set, it is only required for suppliers of that company '
             '(resolved from the website / domain used at registration).',
    )
    sign_template_id = fields.Many2one(
        'sign.template',
        string='Sign Template',
        help='If set, this document is sent for electronic signature when the '
             'supplier registers. The supplier must sign it before submitting '
             'documentation for validation.',
    )
    requires_signature = fields.Boolean(
        string='Requires Signature',
        compute='_compute_requires_signature',
        store=True,
    )

    @api.depends('sign_template_id')
    def _compute_requires_signature(self):
        for record in self:
            record.requires_signature = bool(record.sign_template_id)

    @api.model
    def _domain_for_company(self, company):
        """Document types applicable to a company (or general-only if none).

        - No company on the type → applies to every company.
        - Company set on the type → only that company.
        """
        domain = [('active', '=', True)]
        if company:
            return expression.AND([domain, [
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id),
            ]])
        return expression.AND([domain, [('company_id', '=', False)]])

    @api.model
    def search_for_company(self, company):
        return self.search(
            self._domain_for_company(company),
            order='sequence, name, id',
        )
