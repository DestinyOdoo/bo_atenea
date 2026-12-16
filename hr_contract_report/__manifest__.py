{
    'name': 'HR Contract Report',
    'version': '17.0',
    'category': 'Generic Modules/Human Resources',
    'author': 'Destiny',
    'maintainer': 'Destiny',
    'company': 'Destiny SAS',
    'website': '',
    'depends': [
                'hr_contract',
                'hr_recruitment',
    ],
    'data': [
        'views/contract_section_views.xml',
        'views/contract_format_views.xml',
        'security/ir.model.access.csv',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
