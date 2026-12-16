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


class ContractServiceOrderType(models.Model):
    """Contract or service order type (e.g. Contract, Service Order, Online License)."""

    _name = "res.partner.contract.service.type"
    _description = "Contract / Service Order Type"
    _table = "res_partner_contract_service_type"

    # -------------------------------------------------------------------------
    # Default
    # -------------------------------------------------------------------------
    name = fields.Char(string="Name", required=True)
    description = fields.Text(string="Description")
