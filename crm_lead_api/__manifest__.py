# -*- coding: utf-8 -*-
{
    "name": "BackOffice CRM Lead API",
    "summary": "API REST para crear leads/oportunidades CRM desde sitios web (WordPress y otros).",
    "description": """
        BackOffice CRM Lead API
        =======================
        * Webhook seguro para crear leads desde WordPress u otros sistemas
        * Autenticación por token configurable
        * Registro de auditoría de peticiones API
        * Branding BackOffice SAS
    """,
    "author": "BackOffice SAS",
    "website": "https://boffice.cloud",
    "category": "Sales/CRM",
    "version": "17.0.1.0.3",
    "license": "OPL-1",
    "depends": ["base", "base_setup", "crm", "mail"],
    "data": [
        "data/crm_lead_api_data.xml",
        "security/crm_lead_api_security.xml",
        "security/ir.model.access.csv",
        "views/crm_lead_api_log_views.xml",
        "views/crm_lead_api_config_views.xml",
        "views/res_config_settings_views.xml",
        "views/crm_lead_api_menus.xml",
    ],
    "application": True,
    "installable": True,
}
