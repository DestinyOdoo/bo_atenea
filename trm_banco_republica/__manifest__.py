# -*- coding: utf-8 -*-
{
    'name': "TRM Banco República",
    'version': '17.0.1.0.0',
    'category': 'Accounting',
    'summary': "Consumo automático de la TRM desde datos.gov.co",
    'author': "Ing. Gilberth Cruz",
    'website': "https://www.destiny.com",
    'license': 'OPL-1',
    'depends': ['base', 'account'],
    'data': [
        'data/ir_cron.xml',
        'views/trm_log_view.xml',
        'views/res_currency.xml',
        'security/ir.model.access.csv'
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
