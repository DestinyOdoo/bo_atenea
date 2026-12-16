# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class CrmLeadApiController(http.Controller):
    """API pública para crear leads CRM desde integraciones externas."""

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
        for header in ("X-Crm-Lead-Api-Token", "X-WP-Odoo-Token"):
            token = (http_request.headers.get(header) or "").strip()
            if token:
                return token
        auth = (http_request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def _first_value(self, data, *keys, default=None):
        for key in keys:
            value = data.get(key)
            if value not in (None, "", False):
                return value
        return default

    def _get_process_or_error(self):
        provided = self._extract_api_token()
        if not provided:
            return None, {"status": "error", "message": "No autorizado"}, 401

        mixin = request.env["crm.lead.api.mixin"].sudo()
        process = mixin.get_process_by_token(provided)
        if not process:
            if not request.env["crm.lead.api.process"].sudo().search_count([]):
                mixin.migrate_legacy_config_to_process()
                process = mixin.get_process_by_token(provided)
        if not process:
            has_process = bool(request.env["crm.lead.api.process"].sudo().search_count([
                ("active", "=", True),
                ("api_token", "!=", False),
            ]))
            if not has_process:
                return None, {
                    "status": "error",
                    "message": (
                        "API no configurada. Cree un proceso activo con token en "
                        "CRM Lead API → Procesos API."
                    ),
                }, 503
            return None, {"status": "error", "message": "No autorizado"}, 401
        return process, None, None

    def _map_lead_vals(self, data, process):
        """Mapea payload genérico a campos de crm.lead."""
        team_id = self._first_value(data, "team_id")
        if team_id:
            try:
                team_id = int(team_id)
            except (TypeError, ValueError):
                team_id = False
        if not team_id and process.default_team_id:
            team_id = process.default_team_id.id

        description_parts = []
        mensaje = self._first_value(data, "mensaje", "message", "description")
        if mensaje:
            description_parts.append(str(mensaje))
        for extra_key in (
            "origen", "source", "utm_source", "pagina", "page_url", "url", "process_code",
        ):
            extra_val = data.get(extra_key)
            if extra_val:
                description_parts.append("%s: %s" % (extra_key, extra_val))

        lead_type = self._first_value(data, "type", default=process.lead_type or "lead")
        if lead_type not in ("lead", "opportunity"):
            lead_type = process.lead_type or "lead"

        vals = {
            "name": self._first_value(
                data, "asunto", "name", "subject", default="Nuevo Lead desde API"
            ),
            "contact_name": self._first_value(data, "nombre", "contact_name", "full_name"),
            "email_from": self._first_value(data, "email", "email_from"),
            "phone": self._first_value(data, "telefono", "phone", "mobile"),
            "description": "\n".join(description_parts) if description_parts else False,
            "type": lead_type,
            "company_id": process.company_id.id,
        }
        if team_id:
            vals["team_id"] = team_id
        return vals

    def _api_env(self, model, api_user, company=None):
        env = request.env[model].with_user(api_user)
        if company:
            env = env.with_company(company)
        return env

    def _response_with_log(
        self, endpoint, snapshot, payload, status=200, lead_id=False, api_user=None, process=None
    ):
        try:
            log_env = (
                self._api_env("crm.lead.api.log", api_user)
                if api_user
                else request.env["crm.lead.api.log"].sudo()
            )
            log_env.log_api_call(
                endpoint,
                status,
                snapshot,
                payload,
                lead_id=lead_id,
                process_id=process.id if process else False,
            )
        except Exception:
            _logger.exception("crm_lead_api: no se pudo guardar el log API")
        return self._json_response(payload, status=status)

    def _create_lead_from_payload(self, endpoint):
        snapshot = {}
        try:
            data, body_raw = self._parse_json_body()
            snapshot = self._request_snapshot(body_raw)

            process, auth_error, auth_status = self._get_process_or_error()
            if auth_error:
                return self._response_with_log(endpoint, snapshot, auth_error, auth_status)

            mixin = request.env["crm.lead.api.mixin"].sudo()
            user_error = mixin.get_api_user_error_message(process)
            if user_error:
                return self._response_with_log(
                    endpoint,
                    snapshot,
                    {"status": "error", "message": user_error},
                    503,
                    process=process,
                )

            requested_user = self._first_value(data, "user_id", "salesperson_id")
            api_user = process.resolve_api_user(requested_user)
            if not api_user:
                return self._response_with_log(
                    endpoint,
                    snapshot,
                    {
                        "status": "error",
                        "message": "No hay un usuario válido para crear el lead en este proceso.",
                    },
                    503,
                    process=process,
                )

            lead_vals = self._map_lead_vals(data, process)
            lead_vals["user_id"] = api_user.id
            if not lead_vals.get("name"):
                payload = {"status": "error", "message": "El campo asunto/name es requerido."}
                return self._response_with_log(
                    endpoint, snapshot, payload, 400, api_user=api_user, process=process
                )

            lead = self._api_env(
                "crm.lead", api_user, company=process.company_id
            ).create(lead_vals)
            payload = {
                "status": "success",
                "lead_id": lead.id,
                "process_id": process.id,
                "process_code": process.code or False,
                "company_id": process.company_id.id,
                "user_id": api_user.id,
                "message": "Lead creado exitosamente",
            }
            return self._response_with_log(
                endpoint,
                snapshot,
                payload,
                201,
                lead_id=lead.id,
                api_user=api_user,
                process=process,
            )
        except json.JSONDecodeError:
            payload = {"status": "error", "message": "JSON inválido en el cuerpo de la petición."}
            return self._response_with_log(endpoint, snapshot, payload, 400)
        except Exception as exc:
            _logger.exception("crm_lead_api: error creando lead")
            payload = {"status": "error", "message": str(exc)}
            return self._response_with_log(endpoint, snapshot, payload, 500)

    @http.route(
        "/api/v1/crm_lead",
        type="http",
        auth="none",
        methods=["POST"],
        csrf=False,
    )
    def create_lead(self, **kwargs):
        """Crea un lead CRM desde una integración externa."""
        return self._create_lead_from_payload("/api/v1/crm_lead")

    @http.route(
        "/api/v1/webhook/wordpress_lead",
        type="http",
        auth="none",
        methods=["POST"],
        csrf=False,
    )
    def create_lead_legacy_wordpress(self, **kwargs):
        """Alias legado (compatibilidad). Preferir POST /api/v1/crm_lead."""
        return self._create_lead_from_payload("/api/v1/webhook/wordpress_lead")

    @http.route(
        "/api/v1/crm_lead/health",
        type="http",
        auth="none",
        methods=["GET"],
        csrf=False,
    )
    def health_check(self, **kwargs):
        """Endpoint de salud (sin autenticación)."""
        Process = request.env["crm.lead.api.process"].sudo()
        processes = Process.search([("active", "=", True)])
        with_token = processes.filtered(lambda p: bool(p.api_token))
        return self._json_response({
            "status": "ok",
            "service": "BackOffice CRM Lead API",
            "endpoint": "/api/v1/crm_lead",
            "processes_configured": len(processes),
            "processes_with_token": len(with_token),
            "token_configured": bool(with_token),
        })
