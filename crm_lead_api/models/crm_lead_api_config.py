# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class CrmLeadApiConfig(models.TransientModel):
    _name = "crm.lead.api.config"
    _description = "Configuración CRM Lead API"

    wordpress_api_token = fields.Char(
        string="Token API WordPress / Webhook",
        help="Token enviado en X-WP-Odoo-Token, X-Crm-Lead-Api-Token o Authorization Bearer.",
    )
    api_user_id = fields.Many2one(
        "res.users",
        string="Usuario de integración",
        domain=[("share", "=", False), ("active", "=", True)],
        help="Usuario interno con permisos CRM bajo el cual se crean los leads del webhook. "
             "Obligatorio para que la API funcione.",
    )
    default_team_id = fields.Many2one(
        "crm.team",
        string="Equipo de ventas por defecto",
        help="Equipo asignado al lead si el webhook no envía team_id.",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        icp = self.env["ir.config_parameter"].sudo()
        res["wordpress_api_token"] = icp.get_param("crm_lead_api.wordpress_api_token", "")
        api_user_id = icp.get_param("crm_lead_api.api_user_id")
        if api_user_id:
            try:
                res["api_user_id"] = int(api_user_id)
            except (TypeError, ValueError):
                res["api_user_id"] = False
        team_id = icp.get_param("crm_lead_api.default_team_id")
        if team_id:
            try:
                res["default_team_id"] = int(team_id)
            except (TypeError, ValueError):
                res["default_team_id"] = False
        return res

    def action_save(self):
        self.ensure_one()
        if not self.api_user_id:
            raise ValidationError(
                _("Debe seleccionar un usuario de integración interno con permisos de CRM.")
            )
        if self.api_user_id.share:
            raise ValidationError(_("El usuario de integración no puede ser un usuario portal."))
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("crm_lead_api.wordpress_api_token", self.wordpress_api_token or "")
        icp.set_param("crm_lead_api.api_user_id", str(self.api_user_id.id))
        icp.set_param(
            "crm_lead_api.default_team_id",
            str(self.default_team_id.id) if self.default_team_id else "",
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Configuración guardada"),
                "message": _("Los parámetros de la API CRM Lead se actualizaron correctamente."),
                "type": "success",
                "sticky": False,
            },
        }
