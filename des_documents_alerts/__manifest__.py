{
    'name': 'Documents Alert System',
    'summary': 'Manage contract renewals and document alerts',
    'description': """
Documents Alert System
======================
- Configure alert rules for documents
- Automated email notifications
- Internal alert system
- Alert history tracking
    """,
    'version': '17.0.1.0.1',
    'category': 'Documents',
    "author": "Destiny CO SAS",
    "company": "Destiny CO SAS",
    "maintainer": "Destiny CO SAS",
    "website": "https://destiny.ws",
    'depends': ['mail', 'documents'],
    'data': [
        'security/security_rules.xml',
        'security/ir.model.access.csv',
        'views/documents_inherited_views.xml',
        'views/alert_history_views.xml',
        'views/document_folder_view.xml',
        'views/document_status.xml',
        'data/cron_data.xml',
        'data/mail_template_data.xml',
    ],
    'sequence': -1,
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
