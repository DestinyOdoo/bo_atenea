# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Google Workspace Extended',
    'summary': 'Correos configurables, notificaciones de grupos y baja Gmail con aprobación.',
    'description': """
BackOffice Google Workspace Extended
====================================
Extiende bo_ws_google con:

- Plantilla de correo al crear cuenta Gmail (contraseña temporal al correo personal)
- Notificación al asociar grupos de Gmail
- Flujo de solicitud y aprobación para dar de baja cuentas
- Bloqueo opcional de contraseña durante la solicitud
- Backup de datos e inactivación/archivado de cuenta con trazabilidad completa
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Human Resources',
    'version': '17.0.1.0.8',
    'license': 'OPL-1',
    'depends': [
        'bo_ws_google',
        'mail',
    ],
    'data': [
        'data/sequence_data.xml',
        'data/bo_ws_google_extended_data.xml',
        'data/mail_template_data.xml',
        'security/ir.model.access.csv',
        'views/bo_ws_google_deactivation_request_views.xml',
        'wizard/bo_ws_google_deactivation_request_wizard_views.xml',
        'wizard/bo_ws_google_deactivation_reject_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'views/hr_employee_workspace_views.xml',
        'views/bo_ws_google_extended_menus.xml',
    ],
    'installable': True,
}
