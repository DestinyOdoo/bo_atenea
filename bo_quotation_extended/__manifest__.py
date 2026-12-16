# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Quotation Extended',
    'summary': 'Upload HTML quotation packages (ZIP) and publish them on a public Odoo URL.',
    'description': """
BackOffice Quotation Extended
=============================
Allows uploading a ZIP with index.html (or a single HTML entry) and assets,
extracts it securely, and serves it at a public URL linked to the quotation.

- ZIP upload on sale.order
- Safe unzip (anti Zip Slip), ignore __MACOSX
- Public URL /quotation/<token>/
- CTA bar to open/accept the quotation in the Odoo portal
- Link included when sending the quotation by email
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Sales',
    'version': '17.0.1.1.0',
    'license': 'OPL-1',
    'depends': [
        'sale_management',
        'portal',
        'mail',
    ],
    'data': [
        'security/bo_quotation_extended_security.xml',
        'views/sale_order_views.xml',
        'views/res_company_views.xml',
    ],
    'images': ['static/description/icon.png'],
    'application': False,
    'installable': True,
}
