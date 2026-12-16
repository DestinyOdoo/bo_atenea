# -*- coding: utf-8 -*-


def fix_partner_city_translate(cr):
    cr.execute("""
        UPDATE ir_model_fields
           SET translate = false
         WHERE model = 'res.partner'
           AND name = 'city'
           AND COALESCE(translate, false) = true
    """)


def patch_load_modules():
    try:
        from odoo.modules import loading
    except ImportError:
        return
    if getattr(loading.load_modules, '_bo_city_patched', False):
        return
    original = loading.load_modules

    def load_modules(registry, force_demo=False, status=None, update_module=False):
        if update_module:
            try:
                with registry.cursor() as cr:
                    cr.execute("""
                        SELECT 1 FROM information_schema.tables
                         WHERE table_name = 'ir_model_fields'
                    """)
                    if cr.fetchone():
                        fix_partner_city_translate(cr)
                        cr.commit()
            except Exception:
                pass
        return original(
            registry,
            force_demo=force_demo,
            status=status,
            update_module=update_module,
        )

    load_modules._bo_city_patched = True
    loading.load_modules = load_modules


def post_init_hook(env):
    fix_partner_city_translate(env.cr)
    env['res.company']._migrate_supplier_automation_journals()
    GeminiModel = env['bo.supplier.automation.gemini.model'].sudo()
    GeminiModel._ensure_seed_models()
    params = env['ir.config_parameter'].sudo()
    stored = params.get_param('bo_supplier_automation.gemini_model')
    resolved = GeminiModel.resolve_stored_model(stored)
    if stored != resolved:
        params.set_param('bo_supplier_automation.gemini_model', resolved)
