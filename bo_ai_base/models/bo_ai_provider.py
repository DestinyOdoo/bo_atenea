# -*- coding: utf-8 -*-

from odoo import fields, models


class BoAiProvider(models.Model):
    _name = "bo.ai.provider"
    _description = "AI Provider"
    _order = "sequence, name, id"

    name = fields.Char(string="Name", required=True, translate=True)
    code = fields.Char(
        string="Technical code",
        required=True,
        index=True,
        help="Unique provider identifier, e.g. gemini.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    api_key_param = fields.Char(
        string="API key parameter",
        required=True,
        help="ir.config_parameter key that stores the API key for this provider.",
    )
    default_model_param = fields.Char(
        string="Default model parameter",
        help="ir.config_parameter key for the default model when an agent has no override.",
    )
    description = fields.Text(string="Description")

    _sql_constraints = [
        ("code_uniq", "unique(code)", "The provider code must be unique."),
    ]
