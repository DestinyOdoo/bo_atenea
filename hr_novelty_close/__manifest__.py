# -*- coding: utf-8 -*-

{
    'name': 'Close Novelty for payroll',
    'version': '17.0.1.0',
    'author': 'Quadi',
    'website': 'https://www.quadi.co',
    'category': 'base',
    'summary': "Module to manage events alerts",
    'depends': ['base',
                'mail',
                'hr_novelty',
                'hr_payroll',
                ],
    'data': [
        'views/close_event_view.xml',
        'views/hr_leave_view.xml',
        'views/hr_novelty_view.xml',
        'security/ir.model.access.csv',
    ],
    'installable': True,
    'application': False
}
