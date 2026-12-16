# -*- coding: utf-8 -*-
import json
import logging
import secrets

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class CrmLeadApiController(http.Controller):
    """API pública para crear leads CRM desde integraciones externas (WordPress, etc.)."""

    def _json_response(self, payload, status=200):
        return request.make_response(
            json.dumps(payload, default=str, ensure_ascii=False),
            headers=[("Content-Type", "application/json; charset=utf-8")],
            status=status,
        )

    def _parse_json_body(self):
        raw = request.httprequest.data.decode("utf-8", errors="replace") if request.httprequest.data else ""
        if not raw.strip():
            return {}, raw
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("params"), dict):
            return data["params"], raw
        return data if isinstance(data, dict) else {}, raw

    def _request_snapshot(self, body_raw):
        return {
            "method": request.httprequest.method,
            "path": request.httprequest.path,
            "remote_addr": getattr(request.httprequest, "remote_addr", None) or "",
            "body": body_raw,
        }

    def _extract_api_token(self):
        http_request = request.httprequest
        token = (http_request.headers.get("X-WP-Odoo-Token") or "").strip()
        if token:
            return token
        token = (http_request.headers.get("X-Crm-Lead-Api-Token") or "").strip()
        if token:
            return token
        auth = (http_request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def _validate_api_token(self):
        expected = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("crm_lead_api.wordpress_api_token")
        )
        if not expected:
            return {
                "status": "error",
                "message": (
                    "API no configurada. Defina el parámetro crm_lead_api.wordpress_api_token "
                    "en Ajustes o Parámetros del sistema."
                ),
            }, 503
        provided = self._extract_api_token()
        if not provided or not secrets.compare_digest(provided, expected):
            return {"status": "error", "message": "No autorizado"}, 401
        return None, None

    def _first_value(self, data, *keys, default=None):
        for key in keys:
            value = data.get(key)
            if value not in (None, "", False):
                return value
        return default

    def _map_lead_vals(self, data):
        """Mapea payload WordPress / genérico a campos de crm.lead."""
        ICP = request.env["ir.config_parameter"].sudo()
        team_id = self._first_value(data, "team_id")
        if team_id:
            try:
                team_id = int(team_id)
            except (TypeError, ValueError):
                team_id = False
        if not team_id:
            default_team = ICP.get_param("crm_lead_api.default_team_id")
            team_id = int(default_team) if default_team else False

        description_parts = []
        mensaje = self._first_value(data, "mensaje", "message", "description")
        if mensaje:
            description_parts.append(str(mensaje))
        for extra_key in ("origen", "source", "utm_source", "pagina", "page_url", "url"):
            extra_val = data.get(extra_key)
            if extra_val:
                description_parts.append("%s: %s" % (extra_key, extra_val))

        vals = {
            "name": self._first_value(
                data, "asunto", "name", "subject", default="Nuevo Lead desde Web"
            ),
            "contact_name": self._first_value(data, "nombre", "contact_name", "full_name"),
            "email_from": self._first_value(data, "email", "email_from"),
            "phone": self._first_value(data, "telefono", "phone", "mobile"),
            "description": "\n".join(description_parts) if description_parts else False,
            "type": self._first_value(data, "type", default="lead"),
        }
        if team_id:
            vals["team_id"] = team_id

        user_id = self._first_value(data, "user_id", "salesperson_id")
        if user_id:
            try:
                vals["user_id"] = int(user_id)
            except (TypeError, ValueError):
                pass

        return vals

    def _get_api_user_or_error(self):
        """Usuario de integración configurado (no forzar admin)."""
        mixin = request.env["crm.lead.api.mixin"].sudo()
        message = mixin.get_api_user_error_message()
        if message:
            return None, {"status": "error", "message": message}, 503
        return mixin.get_api_user(), None, None

    def _api_env(self, model, api_user):
        return request.env[model].with_user(api_user)

    def _response_with_log(self, endpoint, snapshot, payload, status=200, lead_id=False, api_user=None):
        try:
            log_env = (
                self._api_env("crm.lead.api.log", api_user)
                if api_user
                else request.env["crm.lead.api.log"].sudo()
            )
            log_env.log_api_call(
                endpoint, status, snapshot, payload, lead_id=lead_id
            )
        except Exception:
            _logger.exception("crm_lead_api: no se pudo guardar el log API")
        return self._json_response(payload, status=status)

    @http.route(
        "/api/v1/webhook/wordpress_lead",
        type="http",
        auth="none",
        methods=["POST"],
        csrf=False,
    )
    def create_lead_from_wordpress(self, **kwargs):
        """Crea un lead CRM desde WordPress u otro sistema externo."""
        endpoint = "/api/v1/webhook/wordpress_lead"
        snapshot = {}
        try:
            data, body_raw = self._parse_json_body()
            snapshot = self._request_snapshot(body_raw)

            auth_error, auth_status = self._validate_api_token()
            if auth_error:
                return self._response_with_log(endpoint, snapshot, auth_error, auth_status)

            api_user, user_error, user_status = self._get_api_user_or_error()
            if user_error:
                return self._response_with_log(endpoint, snapshot, user_error, user_status)

            lead_vals = self._map_lead_vals(data)
            if not lead_vals.get("name"):
                payload = {"status": "error", "message": "El campo asunto/name es requerido."}
                return self._response_with_log(
                    endpoint, snapshot, payload, 400, api_user=api_user
                )

            lead = self._api_env("crm.lead", api_user).create(lead_vals)
            payload = {
                "status": "success",
                "lead_id": lead.id,
                "message": "Lead creado exitosamente",
            }
            return self._response_with_log(
                endpoint, snapshot, payload, 201, lead_id=lead.id, api_user=api_user
            )
        except json.JSONDecodeError:
            payload = {"status": "error", "message": "JSON inválido en el cuerpo de la petición."}
            return self._response_with_log(endpoint, snapshot, payload, 400)
        except Exception as exc:
            _logger.exception("crm_lead_api: error creando lead")
            payload = {"status": "error", "message": str(exc)}
            return self._response_with_log(endpoint, snapshot, payload, 500)

    @http.route(
        "/api/v1/crm_lead/health",
        type="http",
        auth="none",
        methods=["GET"],
        csrf=False,
    )
    def health_check(self, **kwargs):
        """Endpoint de salud (sin autenticación)."""
        icp = request.env["ir.config_parameter"].sudo()
        mixin = request.env["crm.lead.api.mixin"].sudo()
        api_user = mixin.get_api_user()
        return self._json_response({
            "status": "ok",
            "service": "BackOffice CRM Lead API",
            "token_configured": bool(icp.get_param("crm_lead_api.wordpress_api_token")),
            "api_user_configured": bool(api_user),
            "api_user_login": api_user.login if api_user else None,
        })
