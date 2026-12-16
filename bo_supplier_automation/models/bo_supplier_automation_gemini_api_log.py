# -*- coding: utf-8 -*-

from odoo import fields, models


class BoSupplierAutomationGeminiApiLog(models.Model):
    _name = 'bo.supplier.automation.gemini.api.log'
    _description = 'Gemini API Audit Log'
    _order = 'date desc, id desc'

    date = fields.Datetime(
        string='Date',
        default=fields.Datetime.now,
        required=True,
    )
    mail_log_id = fields.Many2one(
        'bo.supplier.automation.mail.log',
        string='Mail Log',
        ondelete='set null',
        index=True,
    )
    call_type = fields.Selection(
        selection=[
            ('extraction', 'Extraction'),
            ('tax_review', 'Tax Review'),
            ('auditor', 'Auditor'),
            ('supplier_match', 'Supplier Match'),
        ],
        string='Call Type',
        default='extraction',
        index=True,
    )
    status_code = fields.Char(string='HTTP Status Code')
    tokens_used = fields.Integer(string='Tokens Used')
    estimated_cost = fields.Float(
        string='Estimated Cost (USD)',
        digits=(16, 6),
    )
    request_summary = fields.Text(string='Request Summary')
    response_summary = fields.Text(string='Response Summary')
