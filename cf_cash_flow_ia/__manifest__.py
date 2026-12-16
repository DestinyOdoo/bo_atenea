# -*- coding: utf-8 -*-
{
    "name": "Cash Flow IA",
    "summary": "Agentes IA de tesorería: revisión bancaria y plan de pagos semanal.",
    "description": """
Cash Flow IA
============
Extensión inteligente de cf_cash_flow sobre la plataforma bo_ai_base.

- Agente de preplanificación semanal: sugiere qué líneas marcar en pre-plan.
- Registro de agentes vía XML para facilitar nuevas capacidades IA.
    """,
    "author": "Destiny",
    "website": "https://destiny.co/",
    "category": "Accounting",
    "version": "17.0.1.2.5",
    "license": "OPL-1",
    "depends": [
        "cf_cash_flow",
        "bo_ai_base",
        "mail",
        "account",
    ],
    "data": [
        "data/cf_cash_flow_ia_agents.xml",
        "data/cf_cash_flow_ia_cron.xml",
        "security/cf_cash_flow_ia_security.xml",
        "security/ir.model.access.csv",
        "views/cf_payment_plan_week_views.xml",
        "views/cf_cash_flow_ia_menus.xml",
    ],
    "application": False,
    "installable": True,
}
