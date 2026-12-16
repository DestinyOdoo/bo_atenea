# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Jira Connector',
    'summary': 'Connect Odoo with Jira: projects, users and monthly worklog hours.',
    'description': """
BackOffice Jira Connector
=========================
Integrates Odoo with Jira Cloud via API token to synchronize:

- Jira projects linked to Odoo projects (by name)
- Jira users linked to HR employees (by email/name)
- Monthly worklog hours per user and project
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Project',
    'version': '17.0.1.0.18',
    'license': 'OPL-1',
    'depends': [
        'base',
        'mail',
        'project',
        'hr',
    ],
    'data': [
        'data/bo_jira_connector_cron.xml',
        'security/bo_jira_connector_security.xml',
        'security/ir.model.access.csv',
        'views/bo_jira_project_views.xml',
        'views/bo_jira_user_views.xml',
        'views/bo_jira_worklog_views.xml',
        'views/bo_jira_api_log_views.xml',
        'views/res_config_settings_views.xml',
        'views/hr_employee_views.xml',
        'views/project_project_views.xml',
        'wizard/bo_jira_sync_worklog_wizard_views.xml',
        'views/bo_jira_connector_menus.xml',
    ],
    'external_dependencies': {
        'python': ['requests'],
    },
    'application': True,
    'installable': True,
}
