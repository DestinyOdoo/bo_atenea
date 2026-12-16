# -*- coding: utf-8 -*-
{
    "name": "BackOffice CRM Lead API",
    "summary": "API REST para crear leads/oportunidades CRM desde sitios web e integraciones externas.",
    "description": """
        BackOffice CRM Lead API
        =======================
        * API segura para crear leads desde formularios web u otros sistemas
        * Múltiples procesos API, cada uno con token y varios usuarios
        * Registro de auditoría de peticiones API
        * Branding BackOffice SAS
    """,
    "author": "BackOffice SAS",
    "website": "https://boffice.cloud",
    "category": "Sales/CRM",
    "version": "17.0.1.1.3",
    "license": "OPL-1",
    "depends": ["base", "base_setup", "crm", "mail"],
    "data": [
        "data/crm_lead_api_data.xml",
        "security/crm_lead_api_security.xml",
        "security/ir.model.access.csv",
        "views/crm_lead_api_log_views.xml",
        "views/crm_lead_api_process_views.xml",
        "wizard/crm_lead_api_process_token_wizard_views.xml",
        "views/res_config_settings_views.xml",
        "views/crm_lead_api_menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "application": True,
    "installable": True,
}
