# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models


class CrmLeadApiLog(models.Model):
    _name = "crm.lead.api.log"
    _description = "CRM Lead API - Log de peticiones HTTP"
    _order = "create_date desc, id desc"

    endpoint = fields.Char(string="Endpoint", required=True, index=True)
    http_status = fields.Integer(string="HTTP status", required=True, index=True)
    success = fields.Boolean(
        string="Exitoso",
        compute="_compute_success",
        store=True,
        index=True,
    )
    process_id = fields.Many2one(
        "crm.lead.api.process",
        string="Proceso API",
        readonly=True,
        ondelete="set null",
        index=True,
    )
    lead_id = fields.Many2one("crm.lead", string="Lead creado", readonly=True, ondelete="set null")
    remote_addr = fields.Char(string="IP remota", readonly=True)
    request_payload = fields.Text(string="Request (sanitizado)", readonly=True)
    response_payload = fields.Text(string="Response", readonly=True)
    error_message = fields.Char(string="Error", readonly=True)

    @api.depends("http_status")
    def _compute_success(self):
        for rec in self:
            rec.success = rec.http_status < 400

    @api.model
    def _sanitize_payload(self, payload):
        if not payload:
            return ""
        if isinstance(payload, (dict, list)):
            data = payload
        else:
            try:
                data = json.loads(payload)
            except (json.JSONDecodeError, TypeError, ValueError):
                return str(payload)
        if isinstance(data, dict):
            redacted = dict(data)
            for key in ("token", "api_token", "api_key", "password"):
                if key in redacted and redacted[key]:
                    redacted[key] = "***REDACTED***"
            return json.dumps(redacted, ensure_ascii=False, indent=2)
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)

    @api.model
    def log_api_call(
        self, endpoint, http_status, request_snapshot, response_data, lead_id=False, process_id=False
    ):
        error_message = False
        if isinstance(response_data, dict):
            error_message = response_data.get("message") or response_data.get("error")
        return self.sudo().create({
            "endpoint": endpoint,
            "http_status": http_status,
            "process_id": process_id or False,
            "lead_id": lead_id or False,
            "remote_addr": (request_snapshot or {}).get("remote_addr") or "",
            "request_payload": self._sanitize_payload(request_snapshot or {}),
            "response_payload": self._sanitize_payload(response_data or {}),
            "error_message": error_message or False,
        })
