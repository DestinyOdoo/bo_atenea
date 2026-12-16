# -*- coding: utf-8 -*-

from odoo import fields, models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    is_quotation_html_asset = fields.Boolean(
        string='Quotation HTML Asset',
        default=False,
        index=True,
    )
    quotation_html_path = fields.Char(
        string='Quotation HTML Relative Path',
        index=True,
        help='Relative path inside the quotation HTML package (e.g. assets/logo.png).',
    )
