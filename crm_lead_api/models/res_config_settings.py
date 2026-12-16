# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    crm_lead_api_wordpress_token = fields.Char(
        string="Token API WordPress / Webhook",
        config_parameter="crm_lead_api.wordpress_api_token",
        help="Token secreto enviado en la cabecera X-WP-Odoo-Token o Authorization: Bearer.",
    )
    crm_lead_api_api_user_id = fields.Many2one(
        "res.users",
        string="Usuario de integración API",
        config_parameter="crm_lead_api.api_user_id",
        domain=[("share", "=", False), ("active", "=", True)],
        help="Usuario interno con permisos CRM para crear leads desde el webhook.",
    )
    crm_lead_api_default_team_id = fields.Many2one(
        "crm.team",
        string="Equipo de ventas por defecto",
        config_parameter="crm_lead_api.default_team_id",
        help="Equipo CRM asignado a los leads creados por la API si no se envía team_id.",
    )
