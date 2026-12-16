# -*- coding: utf-8 -*-
#
# Destiny S.A.S. - Copyright (2019-2022)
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
# email: info@destiny.com
#

from odoo import fields, models


class StockWarehouse(models.Model):
    _inherit = ['stock.warehouse']

    # Add fields to location
    street = fields.Char(string="Street", help="Street location")
    attendance_ids = fields.Many2many(comodel_name='resource.calendar.attendance', string='Attendance',
                                       relation='resource_calendar_attendance_rel')
