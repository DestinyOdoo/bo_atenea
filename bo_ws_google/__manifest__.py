# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Google Workspace',
    'summary': 'Gestión de usuarios y grupos de Gmail / Google Workspace desde Odoo.',
    'description': """
BackOffice Google Workspace
===========================
Integra Odoo con Google Admin SDK (Directory API) para:

- Crear y suspender cuentas Gmail de empleados
- Cambiar contraseñas con asistente dedicado
- Catálogo de grupos de Gmail y sincronización de membresías
- Registro de operaciones y ajustes de conexión independientes de la app Empleados
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Human Resources',
    'version': '17.0.1.0.8',
    'license': 'OPL-1',
    'depends': [
        'base',
        'mail',
        'hr',
    ],
    'data': [
        'security/bo_ws_google_security.xml',
        'security/ir.model.access.csv',
        'views/bo_ws_google_group_views.xml',
        'views/bo_ws_google_log_views.xml',
        'wizard/bo_ws_google_change_password_wizard_views.xml',
        'views/hr_employee_workspace_views.xml',
        'views/res_config_settings_views.xml',
        'views/bo_ws_google_menus.xml',
    ],
    'external_dependencies': {
        'python': [
            'google-api-python-client',
            'google-auth',
        ],
    },
    'application': True,
    'installable': True,
}
