{
    'name': 'Base Destiny',
    'summary': 'Basic Configurations for Destiny',
    'version': '17.0',
    'category': 'base',
    'website': '',
    'author': 'Destiny',
    'application': False,
    'installable': True,
    'external_dependencies': {
        'python': [],
        'bin': [],
    },
    'depends': [
        'base',
        'base_address_extended',
        'hr',
    ],
    'data': [
        'views/res_city_view.xml',
        'views/inherited_res_users.xml',
        'security/groups.xml',
    ],
    'license': 'OPL-1',
}
