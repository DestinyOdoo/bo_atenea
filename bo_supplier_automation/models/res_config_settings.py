# -*- coding: utf-8 -*-

from odoo import api, fields, models

from .gemini_utils import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_EXTRACTION_PROMPT_PARAM,
    GEMINI_MODEL_PARAM,
    GEMINI_MODEL_SELECTION,
    GEMINI_PDF_EXTRACTION_PROMPT,
    GEMINI_PDF_SYSTEM_INSTRUCTION,
    GEMINI_SYSTEM_INSTRUCTION_PARAM,
    resolve_gemini_model,
)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    supplier_automation_gemini_api_key = fields.Char(
        string='Gemini API Key',
        config_parameter='bo_supplier_automation.gemini_api_key',
    )
    supplier_automation_gemini_model = fields.Selection(
        selection=GEMINI_MODEL_SELECTION,
        string='Gemini Model',
        default=DEFAULT_GEMINI_MODEL,
    )
    supplier_automation_gemini_system_instruction = fields.Text(
        string='Gemini System Instruction',
        help='System role for PDF extraction. Leave empty to use the built-in default.',
    )
    supplier_automation_gemini_extraction_prompt = fields.Text(
        string='Gemini Extraction Prompt',
        help='Main prompt sent with each PDF. Leave empty to use the built-in default.',
    )
    supplier_automation_invoice_journal_id = fields.Many2one(
        'account.journal',
        string='Invoice Journal',
        domain="[('type', '=', 'purchase')]",
        help='Purchase journal used when the AI classifies the document as an invoice (factura).',
    )
    supplier_automation_default_journal_id = fields.Many2one(
        'account.journal',
        string='Support Document Journal',
        domain="[('type', '=', 'purchase')]",
        help='Purchase journal used for documento soporte and cuentas de cobro.',
    )
    supplier_automation_default_product_id = fields.Many2one(
        'product.product',
        string='Default Expense Product',
        help='Fallback product when no match is found in the vendor product name/code '
             '(Purchase tab → Vendor pricelist).',
    )
    supplier_automation_async_enabled = fields.Boolean(
        string='Async Mail Processing',
        default=True,
        config_parameter='bo_supplier_automation.async_enabled',
    )
    supplier_automation_queue_batch_size = fields.Integer(
        string='Queue Batch Size',
        default=5,
        config_parameter='bo_supplier_automation.queue_batch_size',
    )
    supplier_automation_auto_dian_ack = fields.Boolean(
        string='Automatic DIAN Acknowledgment (Jorels)',
        default=True,
        config_parameter='bo_supplier_automation.auto_dian_ack',
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        journal_id = params.get_param(
            'bo_supplier_automation.default_journal_id',
        )
        invoice_journal_id = params.get_param(
            'bo_supplier_automation.invoice_journal_id',
        )
        product_id = params.get_param(
            'bo_supplier_automation.default_product_id',
        )
        stored_model = params.get_param(GEMINI_MODEL_PARAM)
        resolved_model = resolve_gemini_model(stored_model)
        if stored_model != resolved_model:
            params.set_param(GEMINI_MODEL_PARAM, resolved_model)
        system_instruction = params.get_param(GEMINI_SYSTEM_INSTRUCTION_PARAM)
        extraction_prompt = params.get_param(GEMINI_EXTRACTION_PROMPT_PARAM)
        res.update(
            supplier_automation_default_journal_id=int(journal_id) if journal_id else False,
            supplier_automation_invoice_journal_id=(
                int(invoice_journal_id) if invoice_journal_id else False
            ),
            supplier_automation_default_product_id=int(product_id) if product_id else False,
            supplier_automation_gemini_model=resolved_model,
            supplier_automation_gemini_system_instruction=(
                system_instruction or GEMINI_PDF_SYSTEM_INSTRUCTION
            ),
            supplier_automation_gemini_extraction_prompt=(
                extraction_prompt or GEMINI_PDF_EXTRACTION_PROMPT
            ),
        )
        return res

    def action_reset_gemini_prompts(self):
        self.ensure_one()
        self.write({
            'supplier_automation_gemini_system_instruction': GEMINI_PDF_SYSTEM_INSTRUCTION,
            'supplier_automation_gemini_extraction_prompt': GEMINI_PDF_EXTRACTION_PROMPT,
        })
        return True

    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        params.set_param(
            'bo_supplier_automation.default_journal_id',
            self.supplier_automation_default_journal_id.id or '',
        )
        params.set_param(
            'bo_supplier_automation.invoice_journal_id',
            self.supplier_automation_invoice_journal_id.id or '',
        )
        params.set_param(
            'bo_supplier_automation.default_product_id',
            self.supplier_automation_default_product_id.id or '',
        )
        params.set_param(
            GEMINI_MODEL_PARAM,
            resolve_gemini_model(self.supplier_automation_gemini_model),
        )
        params.set_param(
            GEMINI_SYSTEM_INSTRUCTION_PARAM,
            (self.supplier_automation_gemini_system_instruction or '').strip(),
        )
        params.set_param(
            GEMINI_EXTRACTION_PROMPT_PARAM,
            (self.supplier_automation_gemini_extraction_prompt or '').strip(),
        )
