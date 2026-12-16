# -*- coding: utf-8 -*-

from odoo import fields, models


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    is_credit_card = fields.Boolean(
        string="Credit card",
        default=False,
        help="If set, payments made from this account are excluded from the week's "
             "'amount paid' total. They remain visible in bank balance lines.",
    )
