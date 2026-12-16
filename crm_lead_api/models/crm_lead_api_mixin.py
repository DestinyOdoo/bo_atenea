# -*- coding: utf-8 -*-
from odoo import api, models, _


class CrmLeadApiMixin(models.AbstractModel):
    _name = "crm.lead.api.mixin"
    _description = "Utilidades de configuración CRM Lead API"

    @api.model
    def get_process_by_token(self, token):
        return self.env["crm.lead.api.process"].find_by_token(token)

    @api.model
    def get_api_user_error_message(self, process=None):
        if process is None:
            return _(
                "Configure al menos un proceso activo en CRM Lead API → Procesos API, "
                "con token y usuarios internos con permisos de CRM."
            )
        user = process.resolve_api_user()
        if not user:
            return _(
                "El proceso '%s' no tiene un usuario válido: configure usuarios "
                "internos activos con permisos de CRM."
            ) % process.name
        return False

    @api.model
    def migrate_legacy_config_to_process(self):
        """Migra token/usuario/equipo antiguos (ir.config_parameter) a un proceso."""
        Process = self.env["crm.lead.api.process"].sudo()
        if Process.search_count([]):
            return Process.browse()

        icp = self.env["ir.config_parameter"].sudo()
        token = (icp.get_param("crm_lead_api.wordpress_api_token") or "").strip()
        # Compatibilidad: también leer la nueva clave si existiera
        if not token:
            token = (icp.get_param("crm_lead_api.api_token") or "").strip()
        user_id_raw = icp.get_param("crm_lead_api.api_user_id")
        team_id_raw = icp.get_param("crm_lead_api.default_team_id")

        user = self.env["res.users"]
        if user_id_raw:
            try:
                user = self.env["res.users"].sudo().browse(int(user_id_raw))
            except (TypeError, ValueError):
                user = self.env["res.users"]
        if not user or not user.exists() or user.share or not user.active:
            return Process.browse()

        team_id = False
        if team_id_raw:
            try:
                team_id = int(team_id_raw)
            except (TypeError, ValueError):
                team_id = False

        return Process.create({
            "name": _("Proceso principal"),
            "code": "main",
            "api_token": token or False,
            "user_ids": [(6, 0, [user.id])],
            "default_user_id": user.id,
            "default_team_id": team_id or False,
            "company_id": user.company_id.id,
            "lead_type": "lead",
        })
