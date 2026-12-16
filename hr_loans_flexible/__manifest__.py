{
    'name': 'Loans with Flexible Payment Periodicity',
    'version': '17.0',
    'category': 'Human Resources',
    'summary': 'Manage loans with flexible payment plans (Weekly, Bi-weekly, Monthly)',
    'description': 'Creates loans with automatic installment breakdowns based on periodicity.',
    'author': 'Your Company',
    'website': 'https://yourcompany.com',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'data/loan_sequence.xml',
        'views/hr_loans_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
