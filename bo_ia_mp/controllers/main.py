# -*- coding: utf-8 -*-

import json
import logging
import secrets

from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError

from odoo.addons.bo_license_client.security import security

_logger = logging.getLogger(__name__)

TOKEN_IA_BO_PARAM = "token.ia.bo"
API_ACCESS_KEY_PARAM = "bo_ia_mp.api_access_key"


class BoIaMpSavedQueryController(http.Controller):
    """API to save and list SELECT-only queries."""

    def _truncate_for_log(self, value, max_len=4000):
        text = json.dumps(value, default=str) if isinstance(value, (dict, list)) else str(value)
        if len(text) <= max_len:
            return text
        return "%s... [truncated %s chars]" % (text[:max_len], len(text) - max_len)

    def _request_snapshot_for_log(self):
        http_request = request.httprequest
        raw_body = http_request.data.decode("utf-8", errors="replace") if http_request.data else ""
        query_params = dict(http_request.args or {})
        Log = request.env["bo.ia.mp.api.log"].sudo()
        return {
            "method": http_request.method,
            "path": http_request.path,
            "query_params": query_params,
            "body": raw_body,
            "user_id": request.env.user.id,
            "remote_addr": getattr(http_request, "remote_addr", None) or "",
            "authorization_summary": Log._authorization_summary_for_log(http_request),
        }

    def _response_with_audit(self, endpoint, data, status=200):
        """Persist token/query API audit row then return JSON HTTP response."""
        try:
            snapshot = self._request_snapshot_for_log()
            request.env["bo.ia.mp.api.log"].sudo().log_api_call(
                endpoint, status, snapshot, data
            )
        except Exception:
            _logger.exception("bo_ia_mp: failed to persist API audit log")
        return self._response(data, status)

    def _response(self, data, status=200):
        try:
            req_snapshot = self._request_snapshot_for_log()
            _logger.info(
                "bo_ia_mp API request=%s response_status=%s response=%s",
                self._truncate_for_log(req_snapshot),
                status,
                self._truncate_for_log(data),
            )
        except Exception:
            _logger.exception("bo_ia_mp: failed to log API exchange")
        return request.make_response(
            json.dumps(data, default=str),
            headers=[
                ("Content-Type", "application/json"),
                ("Access-Control-Allow-Origin", "*"),
            ],
            status=status,
        )

    def _parse_body(self, kwargs):
        if request.httprequest.data:
            return json.loads(request.httprequest.data)
        return kwargs or {}

    def _require_manager(self):
        if not request.env.user.has_group("bo_ia_mp.group_bo_ia_mp_manager"):
            return self._response(
                {"error": "Access denied. Manager group required."},
                status=403,
            )
        return None

    def _bearer_token_from_request(self):
        """Solo header Authorization: Bearer (token.ia.bo). No usa X-Bo-Ia-Mp-Api-Key."""
        http_request = request.httprequest
        auth = (http_request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def _auth_public_api_key_error(self):
        """Valida solo Authorization: Bearer contra token.ia.bo."""
        security.ensure_token_ia_bo(request.env)
        expected = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param(TOKEN_IA_BO_PARAM)
            or ""
        ).strip()
        if not expected:
            return (
                {
                    "error": (
                        "token.ia.bo no está configurado. Actualice el módulo bo_ia_mp "
                        "o defina el parámetro en Ajustes técnicos."
                    ),
                },
                503,
            )
        provided = self._bearer_token_from_request()
        if not provided or not secrets.compare_digest(provided, expected):
            return (
                {
                    "error": (
                        "Invalid or missing Bearer token. Send only "
                        "Authorization: Bearer <token.ia.bo>."
                    ),
                },
                401,
            )
        return None

    def _user_has_bo_ia_mp_manager(self, user=None):
        """Manager BO IA MP: env actual o usuario de sesión (rutas auth=public)."""
        user = user or request.env.user
        if user and user.has_group("bo_ia_mp.group_bo_ia_mp_manager"):
            return True
        uid = getattr(request.session, "uid", None)
        if uid and (not user or user.id != uid):
            session_user = request.env["res.users"].sudo().browse(uid)
            if session_user.exists() and session_user.has_group(
                "bo_ia_mp.group_bo_ia_mp_manager"
            ):
                return True
        return False

    def _auth_manager_or_license_bearer_error(self):
        """
        Para POST /token: usuario manager (sesión o env) o Bearer válido contra
        backoffice.license.bearer_token o token.ia.bo (Ajustes técnicos).
        """
        if self._user_has_bo_ia_mp_manager():
            return None

        provided = self._bearer_token_from_request()
        if not provided:
            return (
                {
                    "error": (
                        "Falta Authorization: Bearer. Use el valor de "
                        "backoffice.license.bearer_token o token.ia.bo "
                        "(Parámetros del sistema), o inicie sesión como usuario "
                        "del grupo Data IA / Manager."
                    ),
                },
                401,
            )

        ICP = request.env["ir.config_parameter"].sudo()
        expected_tokens = []
        license_bearer = (
            ICP.get_param("backoffice.license.bearer_token") or ""
        ).strip()
        if license_bearer:
            expected_tokens.append(license_bearer)
        security.ensure_token_ia_bo(request.env)
        ia_token = (ICP.get_param(TOKEN_IA_BO_PARAM) or "").strip()
        if ia_token:
            expected_tokens.append(ia_token)

        if not expected_tokens:
            return (
                {
                    "error": (
                        "No hay tokens de integración configurados. Instale "
                        "bo_license_client y bo_ia_mp, o defina backoffice.license."
                        "bearer_token y token.ia.bo en Parámetros del sistema."
                    ),
                },
                503,
            )

        for expected in expected_tokens:
            if secrets.compare_digest(provided, expected):
                return None

        return (
            {
                "error": (
                    "Bearer inválido. El header debe coincidir con "
                    "backoffice.license.bearer_token o con token.ia.bo "
                    "(no use bo_ia_mp.api_access_key aquí; ese valor va en el body "
                    "como value/token). Tras reinstalar bo_license_client el bearer "
                    "de licencia cambia: copie el valor actual desde Parámetros del sistema."
                ),
            },
            401,
        )

    def _auth_manager_or_api_key_error(self):
        """Return (error_dict, status) if denied; None if allowed."""
        if request.env.user.has_group("bo_ia_mp.group_bo_ia_mp_manager"):
            return None
        return self._auth_public_api_key_error()

    def _integration_token_from_request(self):
        """Segundo factor en query/execute: X-Bo-Ia-Mp-Token, X-Bo-Ia-Mp-Api-Key o integration_token."""
        http_request = request.httprequest
        for hdr in ("X-Bo-Ia-Mp-Token", "X-Bo-Ia-Mp-Api-Key"):
            header_val = (http_request.headers.get(hdr) or "").strip()
            if header_val:
                return header_val
        if http_request.data:
            try:
                body = json.loads(http_request.data)
                if isinstance(body, dict):
                    return (body.get("integration_token") or "").strip()
            except (json.JSONDecodeError, TypeError, ValueError):
                return ""
        return ""

    def _auth_integration_token_error(self):
        """Valida segundo factor contra bo_ia_mp.api_access_key (definido vía POST /api/bo_ia_mp/token)."""
        if request.env.user.has_group("bo_ia_mp.group_bo_ia_mp_manager"):
            return None
        expected = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param(API_ACCESS_KEY_PARAM)
            or ""
        ).strip()
        if not expected:
            return (
                {
                    "error": (
                        "Clave de integración no configurada. Llame a POST /api/bo_ia_mp/token "
                        "con Authorization: Bearer (backoffice.license.bearer_token o "
                        "token.ia.bo) y body value/token."
                    ),
                },
                503,
            )
        provided = self._integration_token_from_request()
        if not provided or not secrets.compare_digest(provided, expected):
            return (
                {
                    "error": (
                        "Invalid or missing X-Bo-Ia-Mp-Token / X-Bo-Ia-Mp-Api-Key "
                        "(must match bo_ia_mp.api_access_key), or JSON integration_token."
                    ),
                },
                401,
            )
        return None

    @http.route(
        "/api/bo_ia_mp/saved_query",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=False,
    )
    def save_query(self, **kwargs):
        """
        Save a query. Body: {"name": "...", "query": "SELECT ...", "description": "..."}
        Only SELECT queries are accepted.
        """
        try:
            if request.httprequest.data:
                body = json.loads(request.httprequest.data)
            else:
                body = kwargs
            name = body.get("name") or body.get("query_name")
            query = body.get("query") or body.get("sql")
            description = body.get("description", "")
            if not name or not query:
                return self._response(
                    {"error": "name and query are required"},
                    status=400,
                )
            env = request.env
            env["bo.ia.mp.saved.query"].check_access_rights("create")
            record = env["bo.ia.mp.saved.query"].sudo().create({
                "name": name,
                "query": query.strip(),
                "description": description,
            })
            return self._response({
                "id": record.id,
                "name": record.name,
                "message": "Query saved successfully",
            })
        except ValidationError as e:
            return self._response({"error": str(e)}, status=400)
        except json.JSONDecodeError as e:
            return self._response({"error": f"Invalid JSON: {e}"}, status=400)
        except Exception as e:
            _logger.exception("bo_ia_mp save_query failed")
            return self._response({"error": str(e)}, status=500)

    @http.route(
        "/api/bo_ia_mp/token",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def save_token(self, **kwargs):
        """
        Persiste bo_ia_mp.api_access_key (segundo factor en query/execute: X-Bo-Ia-Mp-Token o X-Bo-Ia-Mp-Api-Key).
        Auth: sesión Data IA / Manager, o Authorization: Bearer con
        backoffice.license.bearer_token o token.ia.bo (Parámetros del sistema).
        Body: {"value": "..."} o {"token": "..."} = bo_ia_mp.api_access_key (segundo factor).
        """
        try:
            err = self._auth_manager_or_license_bearer_error()
            if err:
                payload, status = err
                return self._response_with_audit("token", payload, status)

            body = self._parse_body(kwargs)
            token_value = body.get("value") or body.get("token")
            if not token_value:
                return self._response_with_audit(
                    "token",
                    {"error": "token/value is required"},
                    status=400,
                )

            request.env["ir.config_parameter"].sudo().set_param(
                API_ACCESS_KEY_PARAM, str(token_value).strip()
            )
            return self._response_with_audit(
                "token",
                {
                    "key": API_ACCESS_KEY_PARAM,
                    "message": "API access key saved successfully",
                },
            )
        except json.JSONDecodeError as e:
            return self._response_with_audit(
                "token",
                {"error": f"Invalid JSON: {e}"},
                status=400,
            )
        except Exception as e:
            _logger.exception("bo_ia_mp save_token failed")
            return self._response_with_audit(
                "token",
                {"error": str(e)},
                status=500,
            )

    @http.route(
        "/api/bo_ia_mp/query/execute",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def execute_select_query(self, **kwargs):
        """
        Execute SELECT-only query from request body.
        Body: {"query": "SELECT ..."} or {"sql": "SELECT ..."}
        Requiere: Authorization: Bearer <token.ia.bo> y header X-Bo-Ia-Mp-Token o
        X-Bo-Ia-Mp-Api-Key con el valor de bo_ia_mp.api_access_key (POST /api/bo_ia_mp/token).
        Usuario manager omite ambos chequeos.
        """
        try:
            err = self._auth_manager_or_api_key_error()
            if err:
                payload, status = err
                return self._response_with_audit("query_execute", payload, status)
            err = self._auth_integration_token_error()
            if err:
                payload, status = err
                return self._response_with_audit("query_execute", payload, status)

            body = self._parse_body(kwargs)
            query_text = (body.get("query") or body.get("sql") or "").strip()
            if not query_text:
                return self._response_with_audit(
                    "query_execute",
                    {"error": "query/sql is required"},
                    status=400,
                )

            query_model = request.env["bo.ia.mp.saved.query"]
            if not query_model._is_select_only(query_text):
                return self._response_with_audit(
                    "query_execute",
                    {"error": "Only SELECT queries are allowed"},
                    status=400,
                )

            request.env.cr.execute(query_text)
            columns = [d[0] for d in (request.env.cr.description or [])]
            rows = request.env.cr.fetchall() if columns else []
            data = [dict(zip(columns, row)) for row in rows]
            return self._response_with_audit(
                "query_execute",
                {
                    "count": len(data),
                    "data": data,
                },
            )
        except json.JSONDecodeError as e:
            return self._response_with_audit(
                "query_execute",
                {"error": f"Invalid JSON: {e}"},
                status=400,
            )
        except Exception as e:
            _logger.exception("bo_ia_mp execute_select_query failed")
            return self._response_with_audit(
                "query_execute",
                {"error": str(e)},
                status=500,
            )

    @http.route(
        "/api/bo_ia_mp/saved_query",
        type="http",
        auth="user",
        methods=["GET"],
        csrf=False,
    )
    def list_queries(self, **kwargs):
        """List all saved queries (active only by default)."""
        try:
            env = request.env
            env["bo.ia.mp.saved.query"].check_access_rights("read")
            domain = [("active", "=", True)]
            if kwargs.get("include_inactive") in ("1", "true", "True"):
                domain = []
            records = env["bo.ia.mp.saved.query"].sudo().search(
                domain, order="name"
            )
            data = [
                {
                    "id": r.id,
                    "name": r.name,
                    "query": r.query,
                    "description": r.description or "",
                }
                for r in records
            ]
            return self._response({"queries": data})
        except Exception as e:
            _logger.exception("bo_ia_mp list_queries failed")
            return self._response({"error": str(e)}, status=500)

    @http.route(
        "/api/bo_ia_mp/saved_query/execute",
        type="http",
        auth="user",
        methods=["POST"],
        csrf=False,
    )
    def execute_queries(self, **kwargs):
        """
        Execute all active saved queries (same as cron run).
        Returns count of new execution records created.
        """
        try:
            env = request.env
            env["bo.ia.mp.saved.query"].check_access_rights("read")
            model = env["bo.ia.mp.saved.query"]
            model.action_execute_queries()
            return self._response({"message": "Queries executed successfully"})
        except Exception as e:
            _logger.exception("bo_ia_mp execute_queries failed")
            return self._response({"error": str(e)}, status=500)

    @http.route(
        "/api/bo_ia_mp/saved_query/<int:query_id>",
        type="http",
        auth="user",
        methods=["DELETE"],
        csrf=False,
    )
    def delete_query(self, query_id, **kwargs):
        """Delete (or deactivate) a saved query."""
        try:
            env = request.env
            env["bo.ia.mp.saved.query"].check_access_rights("write")
            record = env["bo.ia.mp.saved.query"].sudo().browse(query_id)
            if not record.exists():
                return self._response({"error": "Query not found"}, status=404)
            record.active = False
            return self._response({"message": "Query deactivated"})
        except Exception as e:
            _logger.exception("bo_ia_mp delete_query failed")
            return self._response({"error": str(e)}, status=500)
