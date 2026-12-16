# -*- coding: utf-8 -*-

import json

from odoo import api, fields, models

from .gemini_utils import truncate_text


class BoAiApiLog(models.Model):
    _name = "bo.ai.api.log"
    _description = "AI API Log"
    _order = "create_date desc, id desc"

    agent_id = fields.Many2one(
        comodel_name="bo.ai.agent",
        string="Agent",
        required=True,
        ondelete="cascade",
        index=True,
    )
    provider_id = fields.Many2one(
        related="agent_id.provider_id",
        store=True,
        readonly=True,
    )
    call_type = fields.Char(string="Call type", index=True)
    model_used = fields.Char(string="Model")
    http_status = fields.Char(string="HTTP status", index=True)
    success = fields.Boolean(
        string="Success",
        compute="_compute_success",
        store=True,
        index=True,
    )
    tokens_used = fields.Integer(string="Tokens used")
    estimated_cost = fields.Float(string="Estimated cost (USD)", digits=(16, 8))
    duration_ms = fields.Integer(string="Duration (ms)")
    res_model = fields.Char(string="Related model", index=True)
    res_id = fields.Integer(string="Related record", index=True)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
    )
    request_summary = fields.Text(string="Request summary")
    response_summary = fields.Text(string="Response summary")
    error_message = fields.Text(string="Error")

    @api.depends("http_status")
    def _compute_success(self):
        for rec in self:
            try:
                rec.success = int(rec.http_status or 0) < 400
            except (TypeError, ValueError):
                rec.success = False

    @api.model
    def log_call(
        self,
        agent,
        *,
        call_type,
        model_used,
        http_status,
        tokens_used=0,
        estimated_cost=0.0,
        duration_ms=0,
        res_model=None,
        res_id=None,
        request_summary="",
        response_summary="",
        error_message="",
    ):
        return self.sudo().create({
            "agent_id": agent.id,
            "call_type": call_type or agent.code,
            "model_used": model_used,
            "http_status": str(http_status),
            "tokens_used": tokens_used,
            "estimated_cost": estimated_cost,
            "duration_ms": duration_ms,
            "res_model": res_model,
            "res_id": res_id,
            "request_summary": truncate_text(request_summary, 10000),
            "response_summary": truncate_text(response_summary, 10000),
            "error_message": truncate_text(error_message, 2000),
        })

    @api.model
    def _sanitize_payload_for_log(self, payload):
        try:
            data = json.loads(json.dumps(payload, default=str))
        except (TypeError, ValueError):
            return truncate_text(payload, 10000)
        if isinstance(data, dict):
            for key in list(data.keys()):
                lower = key.lower()
                if "key" in lower or "token" in lower or "secret" in lower:
                    data[key] = "***REDACTED***"
        return truncate_text(json.dumps(data, ensure_ascii=False), 10000)
