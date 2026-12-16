{
    'name': 'Account Extended',
    'summary': 'Account Extended',
    'version': '17.0.0.1',
    'category': 'Accounting',
    'author': 'Destiny',
    'depends': ['account', 'account_reports', 'sale', 'purchase'],
    'data': [
        'data/general_ledger_extended.xml',
        'data/aged_partner_balance_extended.xml',
        'views/account_move_views_extended.xml',
        'views/tax_report_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'account_extended/static/src/js/**/*',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'OPL-1',
}
