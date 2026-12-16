# -*- coding: utf-8 -*-

from odoo import api, fields, models


class BoSupplierAutomationDocumentNamePriority(models.Model):
    _name = 'bo.supplier.automation.document.name.priority'
    _description = 'Document Filename Priority'
    _order = 'priority desc, name'

    name = fields.Char(
        string='Keyword',
        required=True,
        translate=False,
        help='Text searched in the attachment file name (e.g. factura, invoice, '
             'cuenta de cobro). Matching is case-insensitive and accent-insensitive.',
    )
    priority = fields.Integer(
        string='Priority',
        required=True,
        default=50,
        help='Higher values win when several attachments match. '
             'Example: cuenta de cobro=100, factura=80, recibo=70.',
    )
    match_mode = fields.Selection(
        selection=[
            ('contains', 'Contains'),
            ('whole_word', 'Whole word'),
            ('starts_with', 'Starts with'),
        ],
        string='Match mode',
        required=True,
        default='contains',
        help='Contains: keyword may appear anywhere in the file name. '
             'Whole word: keyword must be a separate word (useful for "bill"). '
             'Starts with: file name begins with the keyword (useful for "CC").',
    )
    active = fields.Boolean(default=True)
    note = fields.Char(
        string='Notes',
        help='Optional comment for administrators.',
    )

    _sql_constraints = [
        (
            'name_uniq',
            'unique(name)',
            'This priority keyword already exists.',
        ),
    ]

    @api.model
    def get_active_priorities(self):
        """Active keywords ordered by priority (highest first)."""
        return self.sudo().search([('active', '=', True)], order='priority desc, id')
