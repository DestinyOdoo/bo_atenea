{
    'name': 'Payslip Settlement',
    'version': '17.0',
    'summary': """ """,
    'sequence': 15,
    'category': 'Human Resources',
    'author': 'Destiny',
    'maintainer': 'Destiny',
    'company': 'Destiny SAS',
    'website': '',
    'description': """
    """,
    'depends': ['hr_payroll', 'hr_novelty'],
    'data': [
        'security/ir.model.access.csv',
        'views/type_settlement_view.xml',
        'views/assign_month_view.xml',
        'views/inherited_hr_payslip_view.xml'
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
