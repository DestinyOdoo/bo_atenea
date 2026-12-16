# -*- coding: utf-8 -*-
{
    'name': 'Portal de Ausencias',
    'version': '17.0.1.0.0',
    'category': 'Human Resources/Time Off',
    'summary': 'Permite a los empleados gestionar sus ausencias desde el portal',
    'description': """
        Portal de Ausencias
        ===================
        Este módulo permite a los empleados:
        * Ver sus ausencias desde el portal
        * Crear nuevas solicitudes de ausencia
        * Las ausencias se crean automáticamente en el calendario HR
    """,
    'author': 'Ing Gilberth Cruz',
    'depends': [
        'portal',
        'hr_holidays',
        'website',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/website_menu.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
