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
- Expert tax extraction (Colombia / purchases from abroad)
- Accountant change log (no duplicates)
- Optional auditor AI review after bill creation
- Async mail queue for batch processing
- Jorels DIAN acknowledgment (RADIAN event 030)
- KPI dashboard and analytics
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Accounting',
    'version': '17.0.1.29.0',
    'license': 'OPL-1',
    'post_init_hook': 'post_init_hook',
    'depends': [
        'account',
        'analytic',
        'mail',
        'purchase',
        'l10n_co_edi_jorels',
    ],
    'data': [
        'data/bo_supplier_automation_data.xml',
        'data/bo_supplier_automation_gemini_model_data.xml',
        'data/mail_template_po_document_rejected.xml',
        'data/bo_supplier_automation_cron.xml',
        'security/bo_supplier_automation_security.xml',
        'security/ir.model.access.csv',
        'data/bo_supplier_automation_document_name_priority_data.xml',
        'data/bo_supplier_automation_document_name_priority_cc_update.xml',
        'views/bo_supplier_automation_mail_fail_reason_views.xml',
        'views/bo_supplier_automation_company_synonym_views.xml',
        'views/bo_supplier_automation_document_name_priority_views.xml',
        'views/bo_supplier_automation_mail_log_views.xml',
        'views/bo_supplier_automation_gemini_api_log_views.xml',
        'views/bo_supplier_automation_gemini_model_views.xml',
        'views/bo_supplier_automation_move_change_views.xml',
        'views/account_move_views.xml',
        'views/res_company_views.xml',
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
