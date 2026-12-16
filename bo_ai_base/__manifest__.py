# -*- coding: utf-8 -*-
{
    "name": "BackOffice AI Base",
    "summary": "Plataforma base para agentes IA: conexión Gemini, registro y logs.",
    "description": """
BackOffice AI Base
==================
Módulo base reutilizable para integrar agentes de IA en Odoo.

- Configuración central de proveedor (Google Gemini): API key y modelo.
- Registro de agentes extensible por módulo (XML o código).
- Cliente HTTP unificado con logs de llamadas.
- Punto de entrada ``bo.ai.service`` para invocar agentes por código técnico.

Otros módulos (p. ej. cf_cash_flow_ia, bo_supplier_automation) solo definen
sus agentes en data XML y consumen el servicio base.
    """,
    "author": "BackOffice SAS",
    "website": "https://boffice.cloud",
    "category": "Productivity",
    "version": "17.0.1.1.1",
    "license": "OPL-1",
    "depends": [
        "base",
        "mail",
    ],
    "data": [
        "data/bo_ai_base_data.xml",
        "data/bo_ai_gemini_model_data.xml",
        "security/bo_ai_base_security.xml",
        "security/ir.model.access.csv",
        "views/bo_ai_provider_views.xml",
        "views/bo_ai_agent_views.xml",
        "views/bo_ai_api_log_views.xml",
        "views/bo_ai_gemini_model_views.xml",
        "views/res_config_settings_views.xml",
        "views/bo_ai_base_menus.xml",
    ],
    "external_dependencies": {
        "python": ["requests"],
    },
    "application": True,
    "installable": True,
}
