{
    'name': 'Extracción Lote de Pagos de Nómina',
    'version': '17.0.1.0.1',
    'category': 'Human Resources/Payroll',
    'summary': 'Exportación masiva de pagos de nómina para cargue bancario',
    'description': """
        Módulo para la extracción en lote de datos de nómina para cargue masivo bancario.
        
        Características:
        - Configuración persistente de exportaciones
        - Previsualización de datos antes de generar archivo
        - Generación de archivos Excel (.xls) en formato bancario
        - Historial de archivos generados
        - Auditoría completa del proceso
    """,
    'author': 'Destiny',
    'website': 'https://destiny.co/',
    'license': 'OPL-1',
    'depends': [
        'base',
        'hr',
        'hr_payroll',
        'account',
    ],
    'data': [
        'data/ir_sequence_data.xml',
        'security/ir.model.access.csv',
        'security/security_rule.xml',
        'views/menu_views.xml',
        'views/res_partner_bank_views.xml',
        'views/res_bank_views.xml',
        'views/payroll_bank_export_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}