# -*- coding: utf-8 -*-
{
    'name': 'Exportación PILA',
    'version': '17.0.1.0.0',
    'category': 'Human Resources/Payroll',
    'summary': 'Exportación de archivo PILA para liquidación de aportes parafiscales',
    'description': """
        Módulo para la exportación PILA (Planilla Integrada de Liquidación de Aportes)
        
        Características:
        - Wizard de selección de período y compañía
        - Previsualización de datos antes de generar archivo
        - Validaciones previas al cargue
        - Generación de archivos Excel (.xlsx) en formato PILA
        - Historial de archivos generados
        - Auditoría completa del proceso
        - Partición automática para archivos grandes (>10,000 registros)
    """,
    'author': 'Destiny',
    'website': 'https://destiny.co/',
    'license': 'OPL-1',
    'depends': [
        'base',
        'hr',
        'hr_payroll',
        'hr_contract',
        'hr_holidays',  # Para integración con ausencias
        'l10n_co',
        'l10n_co_edi_jorels',  # Para tipos de documento colombianos
    ],
    'data': [
        'security/security_groups.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/administradoras_data.xml',
        'data/smmlv_data.xml',
        'views/pila_export_views.xml',
        'views/pila_config_views.xml',
        'wizard/pila_export_wizard_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
