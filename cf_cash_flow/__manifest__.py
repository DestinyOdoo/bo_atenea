# -*- coding: utf-8 -*-
{
    "name": "Cash Flow - Configuración y Plan de Pagos",
    "summary": "Configuración de egresos recurrentes y planificación de pagos.",
    "description": """
Cash Flow - Flujo de Caja y Pagos
=================================
Permite:
- Configurar reglas de pagos recurrentes (nómina, créditos, impuestos, servicios, proveedores, etc.).
- Generar planes de pagos en un rango de fechas, consolidando:
  - Pagos fijos proyectados.
  - Facturas de proveedores con fecha de vencimiento en el periodo.
    """,
    "author": "Destiny",
    "website": "https://destiny.co/",
    "category": "Accounting",
    "version": "17.0.1.6.141",
    "license": "OPL-1",
    "depends": [
        "base",
        "mail",
        "account",
        "account_accountant",
        "purchase",
        "hr_payroll",
        "hr_destiny",
    ],
    "data": [
        "security/cf_cash_flow_security.xml",
        "security/ir.model.access.csv",
        "data/cf_expense_type_data.xml",
        "data/cf_bank_code_data.xml",
        "data/cf_cash_flow_sequences.xml",
        "views/res_bank_views.xml",
        "views/res_partner_bank_views.xml",
        "views/cf_expense_type_views.xml",
        "views/cf_payment_configuration_views.xml",
        "views/cf_payment_plan_views.xml",
        "views/cf_distribution_views.xml",
        "views/purchase_order_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/cf_payment_plan_execute_wizard_views.xml",
        "wizard/cf_payment_plan_regenerate_from_date_wizard_views.xml",
        "wizard/cf_payment_plan_line_omit_wizard_views.xml",
        "wizard/cf_payment_plan_postpone_wizard_views.xml",
        "wizard/cf_payment_plan_line_bank_return_wizard_views.xml",
        "wizard/cf_bridge_warning_wizard_views.xml",
        "wizard/cf_payment_plan_line_reset_draft_wizard_views.xml",
        "views/cf_cash_flow_menus.xml",
    ],
    "application": True,
    "assets": {
        "web.assets_backend": [
            "cf_cash_flow/static/src/fields/cf_state_badge_field.js",
            "cf_cash_flow/static/src/fields/cf_state_badge_field.xml",
            "cf_cash_flow/static/src/fields/cf_state_badge_field.scss",
            "cf_cash_flow/static/src/views/cf_enter_stops_edit.js",
            "cf_cash_flow/static/src/views/cf_execute_keep_frozen.xml",
        ],
    },
}
