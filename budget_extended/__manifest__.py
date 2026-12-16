{
    'name': 'Budget Extended',
    'version': '17.0.1.0.0',
    'summary': 'Budget Extended',
    'category': 'Accounting',
    'author': 'Destiny',
    'depends': ['account', 'account_reports', 'account_budget'],
    'data': [
        'security/ir.model.access.csv',
        'views/budget_category_views.xml',
        'views/budget_concept_views.xml',
        'views/budget_subcategory_views.xml',
        'views/compare_budget_lines_views.xml',
        'views/configuration_budget_line_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'OPL-1',
}
