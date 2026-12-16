{
    "name": "BackOffice API Gateway",
    "summary": "External JSON APIs for customers, products, price lists and quotations.",
    "description": """
BackOffice API Gateway
======================
REST-style JSON APIs to integrate external systems with Odoo.

Features:
- Customer query and creation with duplicate checks.
- Product and price list consultation.
- Quotation consultation, creation and sending.
- API key based authentication with access level.
- Request logging with success/error information.
    """,
    "author": "Destiny / BackOffice",
    "website": "https://destiny.co/",
    "category": "Technical",
    "version": "17.0.1.0.0",
    "license": "OPL-1",
    "depends": [
        "base",
        "mail",
        "contacts",
        "product",
        "sale_management",
    ],
    "data": [
        "security/bo_api_gateway_security.xml",
        "security/ir.model.access.csv",
        "views/bo_api_log_views.xml",
        "views/bo_api_gateway_menus.xml",
    ],
    "application": True,
}

