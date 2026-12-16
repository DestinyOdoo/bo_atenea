
{
    'name': 'Postulants',
    'version': '17.0.0.8',
    'summary': 'Postulants',
    'category': 'Human Resources',
    'author': 'Destiny',
    'maintainer': 'Destiny',
    'company': 'Destiny SAS',
    'website': 'https://Destiny.co/',
    'external_dependencies': {
        'python': ['mechanize', 'oauth2']
    },
    'depends': [
        'hr_recruitment',
        'hr_curriculum_vitae',
        'contacts',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/inherited_res_partner_view.xml',
        'views/inherited_hr_applicant_view.xml',
        'views/hr_referred_channel.xml',
        'views/inherited_hr_job.xml',
        'views/inherited_hr_cv_employee_view.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
