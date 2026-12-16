# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Analytic Labor Cost',
    'summary': 'Calculate employee project costs from worklog hours and contract fix/flex wage.',
    'description': """
BackOffice Analytic Labor Cost
==============================
Uses worklog hours linked to employees and projects to calculate
monthly labor cost per project, including analytic account distribution.

- Configurable salary percentage and monthly hours base (default 160)
- Monthly cost base: (fix_wage × salary %) + flex_wage
- Hourly rate: cost base / monthly hours
- Total cost: hours × hourly rate
- Sync wizard by year/month
- Project cost control panel (dashboard) with PDF/Excel export
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Project',
    'version': '17.0.1.9.1',
    'license': 'OPL-1',
    'depends': [
        'bo_jira_connector',
        'hr_contract',
        'hr_destiny',
        'account',
        'analytic',
        'project',
    ],
    'data': [
        'security/bo_analytic_labor_cost_security.xml',
        'security/ir.model.access.csv',
        'views/account_account_views.xml',
        'views/project_partner_brand_views.xml',
        'views/bo_analytic_labor_cost_views.xml',
        'views/hr_contract_views.xml',
        'views/bo_analytic_project_report_views.xml',
        'views/bo_analytic_project_dashboard_views.xml',
        'views/res_config_settings_views.xml',
        'wizard/bo_analytic_labor_sync_wizard_views.xml',
        'wizard/bo_analytic_project_report_wizard_views.xml',
        'report/bo_analytic_project_dashboard_templates.xml',
        'views/bo_analytic_labor_cost_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'bo_analytic_labor_cost/static/src/dashboard/dashboard_action.js',
            'bo_analytic_labor_cost/static/src/dashboard/dashboard_action.xml',
            'bo_analytic_labor_cost/static/src/dashboard/dashboard_action.scss',
        ],
    },
    'external_dependencies': {
        'python': ['xlsxwriter'],
    },
    'application': True,
    'installable': True,
}
