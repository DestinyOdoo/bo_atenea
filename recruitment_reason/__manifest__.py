{
    'name': 'Recruitment Reasons Destiny',
    'version': '17.0',
    'summary': 'Recruitment Reasons Customization for Destiny',
    'category': 'Human Resources',
    'author': 'Destiny',
    'license': 'OPL-1',
    'maintainer': 'Destiny',
    'company': 'Destiny SAS',
    'website': '',
    'depends': [
               'hr_recruitment',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/recruitment_reason_view.xml',
        'views/inherited_recruitment_reason_view.xml',
        'views/job_position_view.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
