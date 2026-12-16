# -*- coding: utf-8 -*-

from odoo import fields, models


class BoSupplierAutomationMailFailReason(models.Model):
    _name = 'bo.supplier.automation.mail.fail.reason'
    _description = 'Supplier Mail Fail Reason'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
