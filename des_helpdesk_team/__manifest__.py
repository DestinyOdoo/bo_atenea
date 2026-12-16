{
    'name': 'External Team Management',
    'version': '17.0.3.0.0',
    'summary': 'Manage External Teams linked with Helpdesk Teams',
    'description': """
        This module allows you to manage external teams associated with helpdesk teams. 
        Features include:
        - Linking vendors to helpdesk teams
        - Managing permissions for external teams
    """,
    'depends': ['helpdesk','portal','mail','documents'],
    'author': 'Destiny CO SAS',
    'company': 'Destiny CO SAS',
    'maintainer': 'Destiny CO SAS',
    'website': 'https://destiny.ws',
    'data': [
        'security/ir.model.access.csv',
        'views/externanal_team_views.xml',
        'views/helpdesk_ticket_views.xml',
        'data/mail.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
