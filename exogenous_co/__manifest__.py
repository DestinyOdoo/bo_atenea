# -*- coding: utf-8 -*-
{
    'name': "Exogenous Colombia Localization",

    'summary': """ 
    Exogenous Colombia - Account Extension""",

    'description': """
    Exogenous Colombia Account Extension""",

    'author': "Digital Hub Consulting",
    'contributors': ['info@digital-hub.co'],
    'website': "https://www.digital-hub.co",

    'category': 'Accounting',
    'version': '17.0.0.0',
    'license': 'OPL-1',

    # any module necessary for this one to work correctly
    'depends': ['web', 'portal', 'account'],

    # always loaded
    'data': [
        # Security
        'security/ir.model.access.csv',
        'security/ir_exogenous_principal_rule.xml',
        # Data
        # Views
        'views/exogenous_concepts_views.xml',
        'views/exogenous_formats_views.xml',
        'views/exogenous_principal_views.xml',
        'views/exogenous_sub_concepts_views.xml',
        'views/exogenous_versions_views.xml',
        'views/consult_sql_configuration_code_views.xml',
        'views/exogenous_prevalidator.xml',
        'views/exogenous_log_attachment_view.xml',
        # Menus,
        'views/menu_views.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
    ],
    'application': True,
    'installable': True,

}
