# -*- coding: utf-8 -*-

from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    supplier_automation_invoice_journal_id = fields.Many2one(
        'account.journal',
        string='Invoice Journal',
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]",
        check_company=True,
        help='Purchase journal used when the document is classified as an invoice (factura).',
    )
    supplier_automation_support_journal_id = fields.Many2one(
        'account.journal',
        string='Support Document Journal',
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]",
        check_company=True,
        help='Purchase journal used for documento soporte and cuentas de cobro.',
    )

    @api.model
    def _migrate_supplier_automation_journals(self):
        """Copy legacy global journal params onto the company that owns them."""
        params = self.env['ir.config_parameter'].sudo()
        Journal = self.env['account.journal'].sudo()
        mapping = (
            (
                'bo_supplier_automation.invoice_journal_id',
                'supplier_automation_invoice_journal_id',
            ),
            (
                'bo_supplier_automation.default_journal_id',
                'supplier_automation_support_journal_id',
            ),
        )
        for param_key, field_name in mapping:
            raw_id = params.get_param(param_key)
            if not raw_id:
                continue
            try:
                journal = Journal.browse(int(raw_id))
            except (TypeError, ValueError):
                continue
            if not journal.exists() or not journal.company_id:
                continue
            company = journal.company_id
            if not company[field_name]:
                company[field_name] = journal.id
