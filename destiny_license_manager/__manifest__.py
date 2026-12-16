# -*- coding: utf-8 -*-
{
    'name': 'Destiny License Manager',
    'version': '17.0.1.0.0',
    'category': 'Tools',
    'summary': 'Sistema de gestión de licencias para módulos Odoo con validación remota y tokens JWT',
    'description': '''
        Sistema de Licenciamiento para Módulos Odoo
        ============================================
        
        * Gestión de licencias de clientes
        * Generación de tokens JWT con expiración configurable
        * Validación remota de licencias
        * Soporte para licencias de suscripción y compra única
        * Log de validaciones y auditoría
        * API REST para validación de clientes
        
        Este módulo actúa como servidor de licencias para validar
        módulos Odoo protegidos con destiny_license_client.
    ''',
    'author': 'Destiny',
    'website': 'https://destinyodoo.com',
    'license': 'OPL-1',
    'depends': ['base', 'mail', 'web'],
    'data': [
        'security/license_security.xml',
        'security/ir.model.access.csv',
        'views/license_client_views.xml',
        'views/license_token_views.xml',
        'views/license_validation_views.xml',
        'views/license_api_log_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}