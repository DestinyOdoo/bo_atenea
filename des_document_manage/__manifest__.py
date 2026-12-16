{
    'name': 'Manage Documents',
    'summary': 'Manage documents with procedures and steps',
    'description': """
Document Management System
==========================
- Manage documents with procedures and steps
    """,
    'version': '17.0.1.0.2',
    "author": "Destiny CO SAS",
    "company": "Destiny CO SAS",
    "maintainer": "Destiny CO SAS",
    "website": "https://destiny.ws",
    'category': 'Document Management',
    'depends': ['web', 'documents', 'spreadsheet'],
    'data': [
        'security/documents_security.xml',
        'security/ir.model.access.csv',
        'views/documents_manage_views.xml',
        'views/documents_procedure_views.xml',
        'views/documents_inherit_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'des_document_manage/static/src/js/documents_procedure.js',
            'des_document_manage/static/src/js/document_inspector_field.js',
            'des_document_manage/static/src/xml/document_inspector.xml',
        ],
    },
    'sequence': -1,
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
