# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    cf_payment_weekday = fields.Selection(
        related="company_id.cf_payment_weekday",
        readonly=False,
    )
