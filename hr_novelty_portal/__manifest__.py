# -*- coding: utf-8 -*-
{
    'name': 'Portal de Novedades',
    'version': '17.0.1.1.0',
    'category': 'Human Resources/Time Off',
    'summary': 'Permite a los empleados gestionar sus novedades desde el portal',
    'description': """
        Portal de Novedades
        ===================
        Este módulo permite a los empleados:
        * Ver sus novedades desde el portal
        * Crear nuevas solicitudes de novedad
        * Las novedades se crean automáticamente en el calendario HR
    """,
    'author': 'Destiny',
    'depends': [
        'portal',
        'hr_novelty',
        'website',
    ],
    'data': [
        'security/hr_novelty_portal_security.xml',
        'security/ir.model.access.csv',
        'data/hr_novelty_event_data.xml',
        'views/hr_novelty_event_group_views.xml',
        'views/website_menu.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
