# -*- coding: utf-8 -*-
{
    'name': 'Destiny License Client',
    'version': '17.0.1.0.0',
    'category': 'Tools',
    'summary': 'Cliente de validación de licencias para módulos Odoo protegidos',
    'description': '''
        Cliente de Licenciamiento para Módulos Odoo
        ==========================================
        
        Este módulo valida licencias contra el servidor de Destiny.
        
        **IMPORTANTE:** Este módulo contiene código de seguridad ofuscado.
        No modifique los archivos de seguridad o el módulo dejará de funcionar.
        
        Características:
        * Validación automática cada 15 días
        * Protección de métodos críticos
        * Almacenamiento seguro de tokens
        * Verificación de UUID de base de datos y dominio
    ''',
    'author': 'Destiny',
    'website': 'https://destinyodoo.com',
    'license': 'OPL-1',
    'depends': ['base', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/license_config_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}