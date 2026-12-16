{
    'name': 'Budget Extended Comparison',
    'version': '17.0.0.0.0',
    'category': 'Accounting/Budgets',
    'summary': 'Compare budgeted values with actual accounting movements',
    'description': """
        This module extends the budget_extended functionality to allow comparison 
        between budgeted values and actual accounting movements.
        
        Features:
        - Configure multiple accounting accounts per budget concept
        - Generate comparative reports between budgeted and actual values
        - Analyze budget execution at the concept level
        - Export data to Excel
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': [
        'account',
        'account_budget',
        'budget_extended',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/budget_comparative_wizard_views.xml',
        'views/budget_lines_views.xml',
        'views/budget_comparative_report_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}