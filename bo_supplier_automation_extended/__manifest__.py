# -*- coding: utf-8 -*-
{
    'name': 'BackOffice Supplier Automation Portal',
    'summary': 'Let suppliers upload one vendor bill or support document per purchase order from the portal.',
    'description': """
BackOffice Supplier Automation Portal
=====================================
Extends Supplier Automation so vendors with access to /my/purchase can
upload a factura or documento soporte (cuenta de cobro) against a confirmed
purchase order.

- Portal page: /my/tus_facturas
- One document per purchase order (retry allowed after error)
- Same Gemini / tax / auditor / DIAN pipeline as email intake
- Status for the supplier: received, processed, error
    """,
    'author': 'BackOffice SAS',
    'website': 'https://boffice.cloud',
    'category': 'Purchases',
    'version': '17.0.1.4.1',
    'license': 'OPL-1',
    'depends': [
        'bo_supplier_automation',
        'purchase',
        'portal',
    ],
    'data': [
        'data/fail_reason_data.xml',
        'views/purchase_order_views.xml',
        'views/portal_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'bo_supplier_automation_extended/static/src/css/portal_tus_facturas.css',
        ],
    },
    'application': False,
    'installable': True,
}
