{
    'name': 'Payment Projection & Payroll Payment',
    'version': '17.0.0.0.0',
    'category': 'Human Resources',
    'summary': 'Manage payroll projections and actual payments',
    'author': 'Destiny',
    'depends': ['base', 'hr', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/payment_projection_sequence.xml',
        'views/payment_projection_views.xml',
        'views/payroll_payment_views.xml'
    ],
    'installable': True,
    'application': True,
}
