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
    'name': "Stock Location Extended",
    'summary': "Stock Location Extended para Colombia by Destiny",
    'description': "Stock Location Extended para Colombia by Destiny",
    'author': "Destiny SAS",
    'license': "OPL-1",
    'version': '17.0.22.03.100039',
    'website': "https://www.destiny.com",
    'images': ['static/images/main_screenshot.png'],
    'support': 'info@destiny.com',
    'depends': [
        'stock',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_location_view.xml',
    ],
    'installable': True,
    'application': False,
}
