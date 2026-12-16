# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Supplier Automation',
    'summary': 'Automate supplier document intake, classification and AI extraction.',
    'description': """
BackOffice Supplier Automation
==============================
Automates the reception, classification, audit and intelligent extraction of
supplier documents (DIAN XML invoices, USD invoices and billing documents)
through an audit log and Google Gemini 1.5 Flash integration.

Features:
- Async mail queue for batch processing
- Jorels DIAN acknowledgment (RADIAN event 030)
- KPI dashboard and analytics
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Accounting',
    'version': '17.0.1.3.0',
    'license': 'OPL-1',
    'depends': [
        'account',
        'mail',
        'purchase',
        'l10n_co_edi_jorels',
    ],
    'data': [
        'data/bo_supplier_automation_data.xml',
        'data/bo_supplier_automation_cron.xml',
        'security/bo_supplier_automation_security.xml',
        'security/ir.model.access.csv',
        'views/bo_supplier_automation_mail_fail_reason_views.xml',
        'views/bo_supplier_automation_company_synonym_views.xml',
        'views/bo_supplier_automation_mail_log_views.xml',
        'views/bo_supplier_automation_gemini_api_log_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'views/bo_supplier_automation_dashboard_views.xml',
        'views/bo_supplier_automation_menus.xml',
    ],
    'external_dependencies': {
        'python': ['requests', 'lxml'],
    },
    'application': True,
    'installable': True,
}
