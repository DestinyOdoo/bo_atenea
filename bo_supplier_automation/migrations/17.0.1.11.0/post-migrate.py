# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Migrate deprecated Gemini model ids and ensure catalog seed exists."""
    from odoo import api, SUPERUSER_ID

    env = api.Environment(cr, SUPERUSER_ID, {})
    GeminiModel = env['bo.supplier.automation.gemini.model'].sudo()
    GeminiModel._ensure_seed_models()
    # Archive deprecated lite if still active from older seeds
    deprecated = GeminiModel.with_context(active_test=False).search([
        ('technical_name', '=', 'gemini-2.5-flash-lite'),
        ('active', '=', True),
    ])
    if deprecated:
        deprecated.write({'active': False})
    params = env['ir.config_parameter'].sudo()
    stored = params.get_param('bo_supplier_automation.gemini_model')
    resolved = GeminiModel.resolve_stored_model(stored)
    if stored != resolved:
        params.set_param('bo_supplier_automation.gemini_model', resolved)
