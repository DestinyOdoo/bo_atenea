# -*- coding: utf-8 -*-
{
    "name": "BackOffice CRM Dashboard",
    "summary": "Commercial pipeline on quotations: value, commission and sales dashboard.",
    "description": """
    BackOffice CRM Dashboard
    ========================
    Adds a commercial pipeline page on the quotation (capex, opex, commission,
    project type) and a Dashboard menu inside Sales.
    - Quotation tab with investment, commission and result
    - Manageable project types
    - Sales dashboard fed by quotations and CRM stages
    """,
    "author": "BackOffice SAS",
    "website": "https://boffice.cloud",
    "category": "Sales",
    "version": "17.0.1.0.6",
    "license": "OPL-1",
    "depends": [
        "sale_management",
        "sale_crm",
        "crm",
        "bo_quotation_extended",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/bo_crm_project_type_data.xml",
        "views/bo_crm_project_type_views.xml",
        "views/crm_stage_views.xml",
        "views/sale_order_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "bo_crm_dashboard/static/src/dashboard/dashboard.scss",
            "bo_crm_dashboard/static/src/dashboard/dashboard.xml",
            "bo_crm_dashboard/static/src/dashboard/dashboard.js",
        ],
    },
    "application": False,
    "installable": True,
}
