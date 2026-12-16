# -*- coding: utf-8 -*-

from odoo import fields, models


class ResBank(models.Model):
    _inherit = "res.bank"

    cf_code_assigned_ids = fields.One2many(
        comodel_name="cf.bank.code",
        inverse_name="recognizer_id",
        string="Códigos que usa en su plantilla",
        help="Código con el que este banco reconoce a cada banco al armar su archivo de pagos.",
    )
    cf_code_received_ids = fields.One2many(
        comodel_name="cf.bank.code",
        inverse_name="bank_id",
        string="Códigos con los que lo reconocen",
        help="Código que cada banco usa para este banco en su propia plantilla.",
    )
