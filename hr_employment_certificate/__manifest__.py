# -*- coding: utf-8 -*-
{
    'name': 'Certificado Laboral',
    'version': '17.0.1.0.0',
    'category': 'Human Resources',
    'summary': 'Certificado laboral con salario fijo, flexible y total; solicitud desde el portal',
    'description': """
        Certificado Laboral
        ===================
        - El empleado puede solicitar su certificado laboral desde el portal.
        - Al crearse se genera un PDF con: nombre, fecha de ingreso (entry_date),
          salario fijo, salario flexible y salario total (desde el contrato activo).
    """,
    'author': 'Destiny',
    'depends': [
        'portal',
        'website',
        'hr',
        'hr_contract',
        'hr_destiny',  # fix_wage_amount, flex_wage_amount en contrato
    ],
    'data': [
        'security/hr_employment_certificate_security.xml',
        'security/ir.model.access.csv',
        'report/employment_certificate_report.xml',
        'views/res_company_views.xml',
        'views/employment_certificate_views.xml',
        'views/portal_templates.xml',
        'views/website_menu.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
