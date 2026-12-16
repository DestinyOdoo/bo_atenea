# -*- coding: utf-8 -*-
{
    "name": "Destiny Account Reports",
    "version": "1.0",
    "category": "Accounting",
    "summary": "Añade campos y reportes personalizados de contabilidad",
    "author": "Destiny",
    "depends": [
        "base",
        "account",
    ],
    "data": [

        "security/ir.model.access.csv",
        # Tu vista para Transaccional / Niveles
        "views/account_account_views.xml",
        # Ahora la vista del wizard queda dentro de wizards/
        "wizards/wizard_balance_by_partner_views.xml",
        "wizards/wizard_balance_by_account_views.xml",
        "wizards/wizard_movement_partner_wizard.xml",
    ],
    "installable": True,
    "application": False,
    "license": "OPL-1",
}


