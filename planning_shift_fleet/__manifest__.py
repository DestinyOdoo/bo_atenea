# __manifest__.py
{
    'name': 'Fleet shift planning',
    'version': '17.0.1.5',
    'author': 'Destiny CO SAS',
    'license': "OPL-1",
    'category': 'Human Resources',
    'summary': 'Manage Fleet shift planning',
    'description': """
        This module allows Fleet shift planning.
    """,
    'depends': ['base', 'hr', 'hr_payroll', 'fleet'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/planning_shift_fleet_views.xml',
        'views/shift_type_views.xml',
        'views/contracts_views.xml',
        'data/contract_data.xml',
        'views/contract_payment_views.xml',
        'data/init_fleet_report.xml',
        'views/report_planning_shift_fleet_views.xml',
        'views/fleet_detailed_report_views.xml',
        'views/planning_shift_fleet_menu.xml',
        'data/planning_shift_fleet_data.xml',
        'views/res_partner_driver_views.xml',
    ],

    'installable': True,
    'application': True,
}

