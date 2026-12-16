# -*- coding: utf-8 -*-

from odoo import _, api, fields, models

from .gemini_utils import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_AUDITOR_ENABLED_PARAM,
    GEMINI_AUDITOR_PROMPT,
    GEMINI_AUDITOR_PROMPT_PARAM,
    GEMINI_AUDITOR_SYSTEM_INSTRUCTION,
    GEMINI_AUDITOR_SYSTEM_PARAM,
    GEMINI_EXTRACTION_PROMPT_PARAM,
    GEMINI_MODEL_PARAM,
    GEMINI_TIMEOUT_PARAM,
    GEMINI_PDF_EXTRACTION_PROMPT,
    GEMINI_PDF_SYSTEM_INSTRUCTION,
    GEMINI_SYSTEM_INSTRUCTION_PARAM,
)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    supplier_automation_gemini_api_key = fields.Char(
        string='Gemini API Key',
        config_parameter='bo_supplier_automation.gemini_api_key',
    )
    supplier_automation_gemini_model = fields.Selection(
        selection='_selection_supplier_automation_gemini_model',
        string='Gemini Model',
        default=DEFAULT_GEMINI_MODEL,
    )
    supplier_automation_gemini_timeout = fields.Integer(
        string='Gemini timeout (seconds)',
        default=240,
        config_parameter=GEMINI_TIMEOUT_PARAM,
        help='HTTP timeout for Gemini API calls. Increase for large PDFs or '
             'heavy tax catalogs (default 240).',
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
        related='company_id.supplier_automation_invoice_journal_id',
        readonly=False,
        domain="[('type', '=', 'purchase'), ('company_id', '=', company_id)]",
        help='Per company. Purchase journal used when the document is an invoice (factura).',
    )
    supplier_automation_default_journal_id = fields.Many2one(
        related='company_id.supplier_automation_support_journal_id',
        readonly=False,
        domain="[('type', '=', 'purchase'), ('company_id', '=', company_id)]",
        help='Per company. Purchase journal used for documento soporte and cuentas de cobro.',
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
    supplier_automation_require_purchase_order = fields.Boolean(
        string='Require Purchase Order for Email',
        default=False,
        config_parameter='bo_supplier_automation.require_purchase_order',
        help='When enabled, incoming emails are processed only if a confirmed '
             'purchase order is identified (XML OrderReference or email subject). '
             'Portal uploads always require a purchase order.',
    )
    supplier_automation_rejection_notify_enabled = fields.Boolean(
        string='Notify supplier on PO validation rejection',
        default=True,
        config_parameter='bo_supplier_automation.rejection_notify_enabled',
        help='When a document linked to a purchase order fails company, vendor, '
             'amount or product validations, email the supplier. Gemini/API '
             'connection errors never trigger this notification.',
    )
    supplier_automation_rejection_mail_template_id = fields.Many2one(
        'mail.template',
        string='PO rejection email template',
        domain="[('model', '=', 'purchase.order')]",
        help='Configurable template sent to the supplier. Leave empty to use '
             'the built-in Supplier Automation rejection template.',
    )
    supplier_automation_queue_batch_size = fields.Integer(
        string='Queue Batch Size',
        default=5,
        config_parameter='bo_supplier_automation.queue_batch_size',
    )
    supplier_automation_auto_dian_ack = fields.Boolean(
        string='Create DIAN Acknowledgment (Jorels)',
        default=True,
        config_parameter='bo_supplier_automation.auto_dian_ack',
        help='When processing a Colombian electronic invoice with CUFE, create '
             'RADIAN event 030 (receipt acknowledgment) in draft. Does not send '
             'it to DIAN unless automatic validation is also enabled.',
    )
    supplier_automation_auto_dian_ack_validate = fields.Boolean(
        string='Validate DIAN Acknowledgment automatically',
        default=False,
        config_parameter='bo_supplier_automation.auto_dian_ack_validate',
        help='If enabled together with Create DIAN Acknowledgment, post the '
             'RADIAN 030 and send it to DIAN automatically. If disabled, the '
             'event stays in draft for manual validation.',
    )
    supplier_automation_auditor_enabled = fields.Boolean(
        string='Enable Auditor AI Review',
        default=False,
        config_parameter=GEMINI_AUDITOR_ENABLED_PARAM,
        help='Disabled by default. After creating the vendor bill, call Gemini again '
             'as an independent auditor. Notes are stored separately from the '
             'accounting agent analysis.',
    )
    supplier_automation_require_matched_taxes = fields.Boolean(
        string='Require matched purchase taxes',
        default=False,
        config_parameter='bo_supplier_automation.require_matched_taxes',
        help='When enabled, the process fails if a required purchase tax is missing '
             'or cannot be matched for the receiver company (no vendor bill is created). '
             'When disabled, the bill is created in manual review and missing taxes are '
             'recorded in fiscal analysis.',
    )
    supplier_automation_uvt_amount = fields.Char(
        string='UVT Amount (COP)',
        default='49799',
        config_parameter='bo_supplier_automation.uvt_amount',
        help='Unidad de Valor Tributario for the current year (e.g. 49799 for 2026). '
             'Used in Gemini tax prompts: 40 UVT for fees, 10 UVT for 3.5%% lease '
             'withholdings (not 27 UVT).',
    )
    supplier_automation_smmlv_amount = fields.Float(
        string='SMMLV Amount (COP)',
        default=1423500.0,
        config_parameter='bo_supplier_automation.smmlv_amount',
        help='Salario mínimo mensual legal vigente. On the supplier portal, social '
             'security support is mandatory when the purchase order amount exceeds '
             'this value.',
    )
    supplier_automation_auditor_system_instruction = fields.Text(
        string='Auditor System Instruction',
        help='System role for the second (auditor) Gemini call. Empty = built-in default.',
    )
    supplier_automation_auditor_prompt = fields.Text(
        string='Auditor Prompt',
        help='Independent prompt for auditor verification. Empty = built-in default.',
    )

    @api.model
    def _selection_supplier_automation_gemini_model(self):
        GeminiModel = self.env['bo.supplier.automation.gemini.model'].sudo()
        GeminiModel._ensure_seed_models()
        return GeminiModel.get_selection()

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        product_id = params.get_param(
            'bo_supplier_automation.default_product_id',
        )
        GeminiModel = self.env['bo.supplier.automation.gemini.model'].sudo()
        GeminiModel._ensure_seed_models()
        stored_model = params.get_param(GEMINI_MODEL_PARAM)
        resolved_model = GeminiModel.resolve_stored_model(stored_model)
        if stored_model != resolved_model:
            params.set_param(GEMINI_MODEL_PARAM, resolved_model)
        system_instruction = params.get_param(GEMINI_SYSTEM_INSTRUCTION_PARAM)
        extraction_prompt = params.get_param(GEMINI_EXTRACTION_PROMPT_PARAM)
        auditor_system = params.get_param(GEMINI_AUDITOR_SYSTEM_PARAM)
        auditor_prompt = params.get_param(GEMINI_AUDITOR_PROMPT_PARAM)
        rejection_template_id = params.get_param(
            'bo_supplier_automation.rejection_mail_template_id',
        )
        if not rejection_template_id:
            default_tmpl = self.env.ref(
                'bo_supplier_automation.mail_template_po_document_rejected',
                raise_if_not_found=False,
            )
            rejection_template_id = default_tmpl.id if default_tmpl else False
        else:
            try:
                rejection_template_id = int(rejection_template_id)
            except (TypeError, ValueError):
                rejection_template_id = False
        res.update(
            supplier_automation_default_product_id=int(product_id) if product_id else False,
            supplier_automation_gemini_model=resolved_model,
            supplier_automation_rejection_mail_template_id=rejection_template_id or False,
            supplier_automation_gemini_system_instruction=(
                system_instruction or GEMINI_PDF_SYSTEM_INSTRUCTION
            ),
            supplier_automation_gemini_extraction_prompt=(
                extraction_prompt or GEMINI_PDF_EXTRACTION_PROMPT
            ),
            supplier_automation_auditor_system_instruction=(
                auditor_system or GEMINI_AUDITOR_SYSTEM_INSTRUCTION
            ),
            supplier_automation_auditor_prompt=(
                auditor_prompt or GEMINI_AUDITOR_PROMPT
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

    def action_reset_auditor_prompts(self):
        self.ensure_one()
        self.write({
            'supplier_automation_auditor_system_instruction': GEMINI_AUDITOR_SYSTEM_INSTRUCTION,
            'supplier_automation_auditor_prompt': GEMINI_AUDITOR_PROMPT,
        })
        return True

    def action_sync_gemini_models(self):
        """Settings button: refresh catalog from Google listModels."""
        self.ensure_one()
        if self.supplier_automation_gemini_api_key:
            self.env['ir.config_parameter'].sudo().set_param(
                'bo_supplier_automation.gemini_api_key',
                self.supplier_automation_gemini_api_key.strip(),
            )
        return self.env['bo.supplier.automation.gemini.model'].action_sync_from_api()

    def action_open_gemini_models(self):
        self.ensure_one()
        self.env['bo.supplier.automation.gemini.model']._ensure_seed_models()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Gemini Models',
            'res_model': 'bo.supplier.automation.gemini.model',
            'view_mode': 'tree,form',
            'target': 'current',
        }

    def action_open_document_name_priorities(self):
        """Open configurable PDF/image filename priorities."""
        self.ensure_one()
        action = self.env.ref(
            'bo_supplier_automation.action_bo_supplier_automation_document_name_priority',
            raise_if_not_found=False,
        )
        if action:
            return action.read()[0]
        return {
            'type': 'ir.actions.act_window',
            'name': _('Document Filename Priorities'),
            'res_model': 'bo.supplier.automation.document.name.priority',
            'view_mode': 'tree,form',
            'target': 'current',
        }

    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        GeminiModel = self.env['bo.supplier.automation.gemini.model'].sudo()
        params.set_param(
            'bo_supplier_automation.default_product_id',
            self.supplier_automation_default_product_id.id or '',
        )
        params.set_param(
            'bo_supplier_automation.rejection_mail_template_id',
            self.supplier_automation_rejection_mail_template_id.id or '',
        )
        params.set_param(
            GEMINI_MODEL_PARAM,
            GeminiModel.resolve_stored_model(self.supplier_automation_gemini_model),
        )
        params.set_param(
            GEMINI_SYSTEM_INSTRUCTION_PARAM,
            (self.supplier_automation_gemini_system_instruction or '').strip(),
        )
        params.set_param(
            GEMINI_EXTRACTION_PROMPT_PARAM,
            (self.supplier_automation_gemini_extraction_prompt or '').strip(),
        )
        params.set_param(
            GEMINI_AUDITOR_SYSTEM_PARAM,
            (self.supplier_automation_auditor_system_instruction or '').strip(),
        )
        params.set_param(
            GEMINI_AUDITOR_PROMPT_PARAM,
            (self.supplier_automation_auditor_prompt or '').strip(),
        )
