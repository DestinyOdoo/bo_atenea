# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Supplier Portal Documents',
    'summary': 'Supplier document requirements, portal upload and validation workflow.',
    'description': """
BackOffice Supplier Portal Documents
====================================
Manage required supplier documentation from the back office and allow
suppliers to upload files through the Odoo portal.

- Configure required document types (RUT, bank certification, ID, etc.)
- Optional Sign templates per document type for electronic signature
- Auto-send signature requests when a supplier registers
- Portal upload with signature status and validation before submission
- Back-office review and supplier validation workflow
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Purchases',
    'version': '17.0.1.4.0',
    'license': 'OPL-1',
    'depends': [
        'base',
        'account',
        'portal',
        'website',
        'purchase',
        'mail',
        'auth_signup',
        'sign',
        'l10n_co',
        'l10n_co_edi_jorels',
        'base_address_extended',
        'partner_destiny',
    ],
    'data': [
        'data/supplier_portal_document_data.xml',
        'data/mail_template_data.xml',
        'security/supplier_portal_document_security.xml',
        'security/ir.model.access.csv',
        'views/supplier_document_type_views.xml',
        'views/supplier_document_line_views.xml',
        'views/supplier_payment_platform_views.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
        'wizard/supplier_document_reject_wizard_views.xml',
        'views/res_config_settings_views.xml',
        'views/supplier_document_notify_config_views.xml',
        'views/website_supplier_registration_templates.xml',
        'views/website_menu.xml',
        'views/supplier_portal_document_menus.xml',
        'views/portal_templates.xml',
        'views/sign_templates.xml',
    ],
    'application': True,
    'installable': True,
    'assets': {
        'web.assets_frontend': [
            'supplier_portal_document/static/src/css/portal_supplier_documents.css',
            'supplier_portal_document/static/src/js/supplier_registration_address.js',
            'supplier_portal_document/static/src/js/sign_supplier_portal_redirect.js',
        ],
        'sign.assets_public_sign': [
            'supplier_portal_document/static/src/js/sign_supplier_portal_redirect.js',
        ],
    },
}
