# -*- coding: utf-8 -*-
import secrets

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CrmLeadApiProcess(models.Model):
    _name = "crm.lead.api.process"
    _description = "Proceso API de creación de leads"
    _order = "name, id"

    name = fields.Char(string="Nombre", required=True)
    code = fields.Char(
        string="Código",
        help="Identificador técnico opcional del proceso (ej. web, partners).",
    )
    active = fields.Boolean(default=True)
    api_token = fields.Char(
        string="Token API",
        copy=False,
        required=True,
        default=lambda self: secrets.token_urlsafe(32),
        help="Token secreto enviado en X-Crm-Lead-Api-Token o Authorization Bearer.",
    )
    token_reveal_pending = fields.Boolean(
        string="Token pendiente de mostrar",
        default=True,
        copy=False,
        help="Si está activo, el token se puede mostrar una vez en claro para copiarlo.",
    )
    user_ids = fields.Many2many(
        "res.users",
        "crm_lead_api_process_users_rel",
        "process_id",
        "user_id",
        string="Usuarios permitidos",
        domain=[("share", "=", False), ("active", "=", True)],
        help="Usuarios internos con los que se pueden crear leads para este proceso.",
    )
    default_user_id = fields.Many2one(
        "res.users",
        string="Usuario por defecto",
        domain=[("share", "=", False), ("active", "=", True)],
        required=True,
        help="Usuario con el que se crea el lead si el payload no envía user_id válido.",
    )
    default_team_id = fields.Many2one(
        "crm.team",
        string="Equipo de ventas por defecto",
        domain="[('company_id', 'in', [False, company_id])]",
        help="Equipo asignado al lead si el payload no envía team_id.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Empresa",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        help="Empresa a la que se asignarán los leads creados por este proceso.",
    )
    lead_type = fields.Selection(
        selection=[
            ("lead", "Lead"),
            ("opportunity", "Oportunidad"),
        ],
        string="Tipo por defecto",
        default="lead",
        required=True,
        help="Tipo CRM usado si el payload no envía type.",
    )
    note = fields.Text(string="Notas")

    _sql_constraints = [
        (
            "crm_lead_api_process_token_uniq",
            "unique(api_token)",
            "El token API debe ser único entre procesos.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault("token_reveal_pending", True)
        return super().create(vals_list)

    @api.constrains("default_user_id", "user_ids")
    def _check_default_user_in_allowed(self):
        for process in self:
            if not process.default_user_id:
                continue
            if process.default_user_id.share:
                raise ValidationError(
                    _("El usuario por defecto debe ser un usuario interno (no portal).")
                )
            if process.user_ids and process.default_user_id not in process.user_ids:
                raise ValidationError(
                    _("El usuario por defecto debe estar en la lista de usuarios permitidos.")
                )
            for user in process.user_ids:
                if user.share:
                    raise ValidationError(
                        _("Los usuarios permitidos deben ser internos (no portal).")
                    )

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if (
            self.default_team_id
            and self.default_team_id.company_id
            and self.company_id
            and self.default_team_id.company_id != self.company_id
        ):
            self.default_team_id = False

    @api.onchange("user_ids")
    def _onchange_user_ids(self):
        if self.user_ids and self.default_user_id not in self.user_ids:
            self.default_user_id = self.user_ids[:1]

    def _action_open_token_wizard(self):
        self.ensure_one()
        token = self.api_token
        # Se consume al abrir: solo una visualización en claro.
        self.token_reveal_pending = False
        return {
            "type": "ir.actions.act_window",
            "name": _("Token API"),
            "res_model": "crm.lead.api.process.token.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_process_id": self.id,
                "default_api_token": token,
            },
        }

    def action_generate_token(self):
        self.ensure_one()
        self.write({
            "api_token": secrets.token_urlsafe(32),
            "token_reveal_pending": True,
        })
        return self._action_open_token_wizard()

    def action_reveal_token(self):
        """Muestra el token en claro solo mientras token_reveal_pending esté activo."""
        self.ensure_one()
        if not self.token_reveal_pending:
            raise UserError(_(
                "El token ya fue mostrado. Use «Generar token» para crear uno nuevo "
                "y verlo otra vez."
            ))
        return self._action_open_token_wizard()

    @api.model
    def find_by_token(self, token):
        token = (token or "").strip()
        if not token:
            return self.browse()
        return self.sudo().search([
            ("api_token", "=", token),
            ("active", "=", True),
        ], limit=1)

    def resolve_api_user(self, requested_user_id=None):
        """Devuelve el usuario con el que se creará el lead."""
        self.ensure_one()
        allowed = self.user_ids or self.default_user_id
        if requested_user_id:
            try:
                requested_user_id = int(requested_user_id)
            except (TypeError, ValueError):
                requested_user_id = False
            if requested_user_id:
                user = self.env["res.users"].sudo().browse(requested_user_id)
                if user.exists() and user in allowed and user.active and not user.share:
                    return user
        if self.default_user_id and self.default_user_id.active and not self.default_user_id.share:
            return self.default_user_id
        return allowed[:1]
