# -*- coding: utf-8 -*-

import json
import logging
import secrets

from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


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

    def _api_key_from_request(self):
        http_request = request.httprequest
        auth = (http_request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return (http_request.headers.get("X-Bo-Ia-Mp-Api-Key") or "").strip()

    def _auth_public_api_key_error(self):
        """Return (error_dict, http_status) if API key invalid; None if OK."""
        expected = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("bo_ia_mp.api_access_key")
        )
        if not expected:
            return (
                {
                    "error": (
                        "API access is not configured. Set system parameter "
                        "bo_ia_mp.api_access_key to a strong secret."
                    ),
                },
                503,
            )
        provided = self._api_key_from_request()
        if not provided or not secrets.compare_digest(provided, expected):
            return (
                {
                    "error": (
                        "Invalid or missing API key. Send Authorization: Bearer <key> "
                        "or header X-Bo-Ia-Mp-Api-Key."
                    ),
                },
                401,
            )
        return None

    def _auth_manager_or_api_key_error(self):
        """Return (error_dict, status) if denied; None if allowed."""
        if request.env.user.has_group("bo_ia_mp.group_bo_ia_mp_manager"):
            return None
        return self._auth_public_api_key_error()

    def _integration_token_from_request(self):
        """Token saved via POST /api/bo_ia_mp/token (ir.config_parameter token.ia.bo)."""
        http_request = request.httprequest
        header_val = (http_request.headers.get("X-Bo-Ia-Mp-Token") or "").strip()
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
        """Return (error_dict, status) if integration token invalid; None if OK."""
        expected = (
            request.env["ir.config_parameter"].sudo().get_param("token.ia.bo")
        )
        if not expected:
            return (
                {
                    "error": (
                        "Integration token not configured. Call POST /api/bo_ia_mp/token first."
                    ),
                },
                503,
            )
        provided = self._integration_token_from_request()
        if not provided or not secrets.compare_digest(provided, expected):
            return (
                {
                    "error": (
                        "Invalid or missing integration token. Send header X-Bo-Ia-Mp-Token "
                        "with the same value stored in token.ia.bo, or JSON field "
                        "integration_token."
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
        Save integration token in ir.config_parameter.
        Body: {"value": "..."} or {"token": "..."}
        Key used: token.ia.bo
        Without Odoo session: set header Authorization: Bearer <bo_ia_mp.api_access_key>
        or X-Bo-Ia-Mp-Api-Key (see System Parameters).
        """
        try:
            err = self._auth_manager_or_api_key_error()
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

            icp = request.env["ir.config_parameter"].sudo()
            icp.set_param("token.ia.bo", token_value)
            return self._response_with_audit(
                "token",
                {
                    "key": "token.ia.bo",
                    "message": "Token saved successfully",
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
        Requires: API access (Bearer / manager) AND integration token matching token.ia.bo
        (header X-Bo-Ia-Mp-Token or body integration_token).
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
