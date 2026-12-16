# -*- coding: utf-8 -*-
{
    'name': 'AvaTax Safe Error Handling',
    'summary': 'Avoid KeyError when AvaTax returns an error without details.',
    'description': """
Fixes a crash in Odoo 17 enterprise account_avatax when clicking
"Compute Taxes" / external tax calculation:

    KeyError: 'details'
    in account_external_tax_mixin._handle_response

AvaTax sometimes returns error payloads without a ``details`` list
(only message/code). Standard code assumes ``error['details']`` always
exists and raises KeyError, hiding the real tax service message.

This module normalizes the response so the user sees the AvaTax error
instead of an RPC traceback.
    """,
    'author': 'Destiny',
    'website': 'https://destiny.co/',
    'category': 'Accounting',
    'version': '17.0.1.0.0',
    'license': 'LGPL-3',
    'depends': [
        'account_avatax',
    ],
    'installable': True,
    'application': False,
}
