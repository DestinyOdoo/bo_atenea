# -*- coding: utf-8 -*-
{
    'name' : 'Destiny Debranding',
    'version': '17.0.0.0.0',
    'summary': 'Debranding Module',
    'sequence': 10,
    'Description':'Debranding of the module',   
    'category': '',
    'website': 'https://Destiny.co/',
    'depends': [
    'web',
    'mail',
    'portal',
    'auth_signup',
    ],
    'data': [
        'views/mail_views.xml',
        'views/portal_views.xml',
        'views/web_views.xml',
        'views/login_page_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
