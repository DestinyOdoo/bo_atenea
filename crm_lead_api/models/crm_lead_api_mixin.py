# -*- coding: utf-8 -*-
from odoo import api, models, _
from odoo.exceptions import UserError


class CrmLeadApiMixin(models.AbstractModel):
    _name = "crm.lead.api.mixin"
    _description = "Utilidades de configuración CRM Lead API"

    @api.model
    def _get_api_user_id_param(self):
        return (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("crm_lead_api.api_user_id")
        )

    @api.model
    def get_api_user(self):
        """Usuario interno configurado para crear leads vía webhook."""
        user_id_raw = self._get_api_user_id_param()
        if not user_id_raw:
            return self.env["res.users"]
        try:
            user_id = int(user_id_raw)
        except (TypeError, ValueError):
            return self.env["res.users"]
        user = self.env["res.users"].sudo().browse(user_id)
        if not user.exists() or not user.active or user.share:
            return self.env["res.users"]
        return user

    @api.model
    def get_api_user_error_message(self):
        user_id_raw = self._get_api_user_id_param()
        if not user_id_raw:
            return _(
                "Configure un usuario de integración en CRM Lead API → Configuración API. "
                "Debe ser un usuario interno con permisos de CRM."
            )
        user = self.get_api_user()
        if not user:
            return _(
                "El usuario de integración configurado no es válido: debe existir, "
                "estar activo y ser usuario interno (no portal)."
            )
        return False

    @api.model
    def check_api_user_configured(self):
        message = self.get_api_user_error_message()
        if message:
            raise UserError(message)
        return self.get_api_user()
