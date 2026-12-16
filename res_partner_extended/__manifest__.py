# -*- coding: utf-8 -*-
#
# Destiny CO S.A.S. - Copyright (2019-2022)
#
# This file is part of partner_extended.
#
# partner_extended is free software: you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# partner_extended is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with partner_extended.  If not, see <https://www.gnu.org/licenses/>.
#
# email: info@destiny.ws
#

{
    'name': "Res Partner Extended para Colombia",
    'summary': "Partner Extended para Colombia by Destiny",
    'description': "Partner Extended para Colombia by Destiny",
    'author': "Destiny SAS",
    'license': "OPL-1",
    'version': '17.0.22.03.100043',
    'website': "https://www.destiny.com",
    'images': ['static/images/main_screenshot.png'],
    'support': 'info@destiny.com',
    'depends': [
        'base',
        'product',
        'l10n_co',
        'l10n_latam_base',
        'update_from_csv',
    ],
    'data': [
        'security/res_partner_extended_security.xml',
        'security/ir.model.access.csv',
        'data/contract_service_order_type_data.xml',
        'views/res_partner_view.xml',
        'views/l10n_latam_identification_type_views.xml',
        'views/supplier_type_views.xml',
        'views/supplier_evaluation_views.xml',
        'views/contract_service_order_type_views.xml',
    ],
    'installable': True,
    'application': False,
}
