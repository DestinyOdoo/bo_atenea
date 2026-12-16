{
    'name': 'LinkedIn Connect',
    'version': '17.0.0.3',
    'summary': 'LinkedIn Connect',
    'category': 'Human Resources',
    'author': 'Destiny',
    'maintainer': 'Destiny',
    'company': 'Destiny SAS',
    'website': '',
    'external_dependencies': {
        'python': ['mechanize']
    },
    'depends': [
        'postulants',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/linkedin_data_configuration_views.xml',
        'views/inherited_hr_applicant_view.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': True,
    'license': 'OPL-1',
}
