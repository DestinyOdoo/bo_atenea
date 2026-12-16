# -*- coding: utf-8 -*-

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class BoAiAgent(models.Model):
    _name = "bo.ai.agent"
    _description = "AI Agent"
    _order = "module_name, sequence, name, id"

    name = fields.Char(string="Name", required=True, translate=True)
    code = fields.Char(
        string="Technical code",
        required=True,
        index=True,
        help="Unique agent identifier used in code, e.g. cf_cash_flow.week_preplan_advisor.",
    )
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    module_name = fields.Char(
        string="Source module",
        required=True,
        index=True,
        help="Technical name of the Odoo module that registered this agent.",
    )
    provider_id = fields.Many2one(
        comodel_name="bo.ai.provider",
        string="Provider",
        required=True,
        ondelete="restrict",
    )
    model_name = fields.Selection(
        selection="_selection_model_name",
        string="Model override",
        help="Leave empty to use the global default model from settings.",
    )
    response_format = fields.Selection(
        [
            ("json", "JSON"),
            ("text", "Plain text"),
        ],
        string="Response format",
        default="json",
        required=True,
    )
    temperature = fields.Float(
        string="Temperature",
        default=0.2,
        help="Generation temperature (0 = deterministic, 1 = creative).",
    )
    system_instruction = fields.Text(
        string="System instruction",
        required=True,
        translate=True,
        help="Role and constraints sent as system instruction to the model.",
    )
    prompt_template = fields.Text(
        string="Prompt template",
        translate=True,
        help="Optional default user prompt. Domain modules may append runtime context.",
    )
    target_odoo_model = fields.Char(
        string="Target Odoo model",
        help="Optional technical model name this agent is designed for (documentation/UI).",
    )
    description = fields.Text(string="Description", translate=True)
    log_count = fields.Integer(compute="_compute_log_count")

    _sql_constraints = [
        ("code_uniq", "unique(code)", "The agent code must be unique."),
    ]

    @api.model
    def _selection_model_name(self):
        GeminiModel = self.env["bo.ai.gemini.model"].sudo()
        GeminiModel._ensure_seed_models()
        return GeminiModel.get_selection()

    @api.constrains("code")
    def _check_code_format(self):
        pattern = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"
        for agent in self:
            if not agent.code or not re.match(pattern, agent.code):
                raise ValidationError(
                    _("Agent code must look like module.feature_name, e.g. cf_cash_flow.week_advisor.")
                )

    @api.constrains("temperature")
    def _check_temperature(self):
        for agent in self:
            if agent.temperature < 0.0 or agent.temperature > 2.0:
                raise ValidationError(_("Temperature must be between 0 and 2."))

    def _compute_log_count(self):
        log_data = self.env["bo.ai.api.log"].read_group(
            [("agent_id", "in", self.ids)],
            ["agent_id"],
            ["agent_id"],
        )
        mapped = {item["agent_id"][0]: item["agent_id_count"] for item in log_data}
        for agent in self:
            agent.log_count = mapped.get(agent.id, 0)

    def action_open_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("API Logs"),
            "res_model": "bo.ai.api.log",
            "view_mode": "tree,form",
            "domain": [("agent_id", "=", self.id)],
            "context": {"default_agent_id": self.id},
        }

    @api.model
    def get_agent_by_code(self, code):
        agent = self.search([("code", "=", code), ("active", "=", True)], limit=1)
        if not agent:
            raise UserError(_("AI agent '%s' is not registered or is inactive.") % code)
        return agent
