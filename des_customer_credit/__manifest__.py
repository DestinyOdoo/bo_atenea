{
    'name': 'Manage Customer Credit',
    'summary': 'Manage customer credit in sale order',
    'description': """
Manage Customer Credit
======================
- Calculation of Credit amoount of customer.
- History Of Credit amount in sale.order
    """,
    'version': '17.0.1.0.2',
    'category': 'Other',
    "author": "Destiny CO SAS",
    "company": "Destiny CO SAS",
    "maintainer": "Destiny CO SAS",
    "website": "https://destiny.ws",
    'depends': ['contacts', 'sale_management', 'account_accountant'],
    'data': [
        'security/ir.model.access.csv',
        'security/credit_security.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'report/credit_report_view.xml',
        'report/credit_report_template.xml'
    ],
    'sequence': -1,
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
