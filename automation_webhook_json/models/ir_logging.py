# -*- coding: utf-8 -*-
from odoo import fields, models


class IrLogging(models.Model):
    _inherit = 'ir.logging'

    webhook_rule_id = fields.Many2one(
        'base.automation',
        string='Webhook Rule',
        index=True,
        help="Regla de automatización (webhook) relacionada a este log."
    )