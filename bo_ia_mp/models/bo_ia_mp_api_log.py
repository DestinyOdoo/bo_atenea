# -*- coding: utf-8 -*-

import json

from odoo import api, fields, models
from odoo.addons.bo_license_client.security.security import require_valid_license


class BoIaMpApiLog(models.Model):
    _name = "bo.ia.mp.api.log"
    _description = "BO IA MP - HTTP API request log"
    _order = "create_date desc, id desc"

    endpoint = fields.Selection(
        [
            ("token", "Token API"),
            ("query_execute", "Query execute API"),
        ],
        string="Endpoint",
        required=True,
        index=True,
    )
    http_status = fields.Integer(string="HTTP status", required=True, index=True)
    success = fields.Boolean(
        string="Success",
        compute="_compute_success",
        store=True,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Odoo user",
        readonly=True,
        ondelete="set null",
    )
    remote_addr = fields.Char(string="Remote address", readonly=True)
    request_payload = fields.Text(
        string="Request (sanitized)",
        readonly=True,
        help="Sanitized snapshot: secrets replaced; body keys value/token/integration_token masked.",
    )
    response_payload = fields.Text(
        string="Response",
        readonly=True,
        help="JSON response sent to the client (truncated if very large).",
    )
    error_message = fields.Char(
        string="Error summary",
        readonly=True,
        help="Filled when the response JSON contains an error key.",
    )

    @api.depends("http_status")
    def _compute_success(self):
        for rec in self:
            rec.success = rec.http_status < 400

    @api.model
    def _sanitize_body_json(self, body_str):
        """Mask sensitive keys in JSON body string."""
        if not body_str or not body_str.strip():
            return body_str or ""
        try:
            data = json.loads(body_str)
        except (json.JSONDecodeError, TypeError, ValueError):
            return body_str
        if not isinstance(data, dict):
            return body_str
        redacted = dict(data)
        for key in ("value", "token", "integration_token"):
            if key in redacted and redacted[key]:
                redacted[key] = "***REDACTED***"
        return json.dumps(redacted, ensure_ascii=False)

    @api.model
    def _sanitize_request_snapshot(self, snapshot):
        """Return JSON string safe to store (no raw API keys or tokens)."""
        if not snapshot:
            return ""
        snap = dict(snapshot)
        body = snap.get("body") or ""
        snap["body"] = self._sanitize_body_json(body)
        auth = (snap.get("authorization_summary") or "").strip()
        if auth:
            snap["authorization_summary"] = auth
        return json.dumps(snap, ensure_ascii=False, default=str)

    @api.model
    def _authorization_summary_for_log(self, http_request):
        """Describe auth headers without revealing secrets."""
        parts = []
        auth = (http_request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer ") and len(auth) > 7:
            parts.append("Authorization: Bearer ***")
        elif auth:
            parts.append("Authorization: [set]")
        if (http_request.headers.get("X-Bo-Ia-Mp-Api-Key") or "").strip():
            parts.append("X-Bo-Ia-Mp-Api-Key: ***")
        if (http_request.headers.get("X-Bo-Ia-Mp-Token") or "").strip():
            parts.append("X-Bo-Ia-Mp-Token: ***")
        return "; ".join(parts)

    @api.model
    def _response_text_for_storage(self, data, max_len=65535):
        text = json.dumps(data, default=str, ensure_ascii=False)
        if len(text) <= max_len:
            return text
        return "%s\n... [truncated, total %s chars]" % (text[: max_len - 80], len(text))

    @api.model
    def _error_message_from_response(self, data):
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            return err if isinstance(err, str) else str(err)[:512]
        return False

    @api.model
    @require_valid_license
    def log_api_call(self, endpoint, http_status, request_snapshot, response_data):
        """Create a log line (sudo from controller)."""
        vals = {
            "endpoint": endpoint,
            "http_status": int(http_status),
            "user_id": request_snapshot.get("user_id") or False,
            "remote_addr": request_snapshot.get("remote_addr") or False,
            "request_payload": self._sanitize_request_snapshot(request_snapshot),
            "response_payload": self._response_text_for_storage(response_data),
            "error_message": self._error_message_from_response(response_data),
        }
        return self.sudo().create(vals)
