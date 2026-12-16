# -*- coding: utf-8 -*-
{
    'name': 'AvaTax Partner Form Compatibility',
    'summary': 'Adds partner_address_country div so account_avatax can install.',
    'description': """
Workaround for Odoo 17 enterprise account_avatax install error:

    Element '<xpath expr="//div[@name='partner_address_country']">'
    cannot be located in parent view

Cause on Destiny:
  hr_destiny replaces o_address_format. Avatax (priority 16) validates
  before sibling views with higher priority, so a late wrap does not help.

This module inherits hr_destiny's partner form view (child inherit), so the
named div is present before account_avatax's xpath runs.

Install / upgrade order:
  1. Upgrade hr_destiny (includes the div in its address replace)
  2. Install/upgrade this module
  3. Install account_avatax
    """,
    'author': 'Destiny',
    'website': 'https://destiny.co/',
    'category': 'Accounting',
    'version': '17.0.1.0.1',
    'license': 'LGPL-3',
    'depends': [
        'hr_destiny',
    ],
    'data': [
        'views/res_partner_views.xml',
    ],
    'installable': True,
    'application': False,
}
