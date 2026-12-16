{
    'name': 'Helpdesk Vendor Assignment and Notifications',
    'version': '17.0.1.0.1',
    'category': 'Helpdesk',
    'summary': 'Enhance Helpdesk with Vendor Assignment and Email Notifications',
    'description': """
        This module extends the Helpdesk functionality by adding a new 'Vendor' field 
        to helpdesk tickets. It allows assigning a vendor (user) to each ticket and 
        includes functionality to send email notifications based on the vendor assignment.
    """,
    'depends': ['helpdesk', 'des_helpdesk_team'],
    'author': 'Destiny CO SAS',
    'company': 'Destiny CO SAS',
    'maintainer': 'Destiny CO SAS',
    'website': 'https://destiny.ws',
    'data': [
        'views/helpdesk_views.xml',
    ],

    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OPL-1',
}
