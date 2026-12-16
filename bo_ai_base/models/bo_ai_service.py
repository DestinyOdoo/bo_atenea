# -*- coding: utf-8 -*-

import json
import time

import requests

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _

from .gemini_utils import (
    GEMINI_API_KEY_PARAM,
    GEMINI_MODEL_PARAM,
    GEMINI_TIMEOUT_PARAM,
    sanitize_api_key_for_log,
    truncate_text,
)


class BoAiService(models.AbstractModel):
    _name = "bo.ai.service"
    _description = "AI Service"

    @api.model
    def _get_param(self, key, default=""):
        return self.env["ir.config_parameter"].sudo().get_param(key, default)

    @api.model
    def _resolve_model_name(self, agent):
        GeminiModel = self.env["bo.ai.gemini.model"].sudo()
        GeminiModel._ensure_seed_models()
        if agent.model_name:
            return GeminiModel.resolve_stored_model(agent.model_name)
        provider = agent.provider_id
        if provider.default_model_param:
            stored = self._get_param(provider.default_model_param)
            return GeminiModel.resolve_stored_model(stored)
        return GeminiModel.resolve_stored_model(self._get_param(GEMINI_MODEL_PARAM))

    @api.model
    def _get_api_key(self, agent):
        param = agent.provider_id.api_key_param or GEMINI_API_KEY_PARAM
        api_key = (self._get_param(param) or "").strip()
        if not api_key:
            raise UserError(
                _("AI provider API key is not configured. Go to Settings → AI Base.")
            )
        return api_key

    @api.model
    def _get_timeout(self):
        try:
            return int(self._get_param(GEMINI_TIMEOUT_PARAM, "120"))
        except (TypeError, ValueError):
            return 120

    @api.model
    def _build_user_text(self, agent, user_prompt=None, context_data=None):
        parts = []
        if agent.prompt_template:
            parts.append(agent.prompt_template.strip())
        if context_data is not None:
            if isinstance(context_data, (dict, list)):
                parts.append(json.dumps(context_data, ensure_ascii=False, indent=2, default=str))
            else:
                parts.append(str(context_data))
        if user_prompt:
            parts.append(user_prompt.strip())
        if not parts:
            raise UserError(_("No prompt content was provided for agent '%s'.") % agent.code)
        return "\n\n".join(parts)

    @api.model
    def _build_parts(self, agent, user_prompt=None, context_data=None, extra_parts=None):
        parts = [{"text": self._build_user_text(agent, user_prompt, context_data)}]
        if extra_parts:
            parts.extend(extra_parts)
        return parts

    @api.model
    def generate_content(
        self,
        agent_code,
        *,
        user_prompt=None,
        context_data=None,
        extra_parts=None,
        call_type=None,
        res_model=None,
        res_id=None,
    ):
        """Call the configured provider for ``agent_code`` and return raw text."""
        agent = self.env["bo.ai.agent"].get_agent_by_code(agent_code)
        if agent.provider_id.code != "gemini":
            raise UserError(
                _("Provider '%s' is not supported yet.") % agent.provider_id.code
            )
        return self._gemini_generate(
            agent,
            parts=self._build_parts(agent, user_prompt, context_data, extra_parts),
            call_type=call_type or agent_code,
            res_model=res_model,
            res_id=res_id,
        )

    @api.model
    def generate_json(
        self,
        agent_code,
        *,
        user_prompt=None,
        context_data=None,
        extra_parts=None,
        call_type=None,
        res_model=None,
        res_id=None,
    ):
        """Like generate_content but parses and returns a JSON object."""
        agent = self.env["bo.ai.agent"].get_agent_by_code(agent_code)
        text = self.generate_content(
            agent_code,
            user_prompt=user_prompt,
            context_data=context_data,
            extra_parts=extra_parts,
            call_type=call_type,
            res_model=res_model,
            res_id=res_id,
        )
        if agent.response_format != "json":
            return {"text": text}
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise UserError(_("AI agent '%s' returned invalid JSON: %s") % (agent_code, exc)) from exc

    @api.model
    def _gemini_generate(self, agent, parts, call_type, res_model=None, res_id=None):
        api_key = self._get_api_key(agent)
        model = self._resolve_model_name(agent)
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "%s:generateContent?key=%s" % (model, api_key)
        )
        generation_config = {
            "temperature": agent.temperature,
        }
        if agent.response_format == "json":
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {
                "parts": [{"text": agent.system_instruction}],
            },
            "contents": [{"parts": parts}],
            "generationConfig": generation_config,
        }
        request_summary = self.env["bo.ai.api.log"]._sanitize_payload_for_log({
            "url_model": model,
            "api_key": sanitize_api_key_for_log(api_key),
            "call_type": call_type,
            "parts_count": len(parts),
            "response_format": agent.response_format,
        })

        started = time.time()
        response = requests.post(url, json=payload, timeout=self._get_timeout())
        duration_ms = int((time.time() - started) * 1000)
        status_code = response.status_code
        tokens_used = 0
        estimated_cost = 0.0
        response_text = response.text
        error_message = ""

        try:
            body = response.json()
            usage = body.get("usageMetadata", {})
            tokens_used = (
                usage.get("promptTokenCount", 0)
                + usage.get("candidatesTokenCount", 0)
            )
            estimated_cost = tokens_used * 0.00000035
            if response.ok:
                candidates = body.get("candidates", [])
                if candidates:
                    gemini_parts = candidates[0].get("content", {}).get("parts", [])
                    if gemini_parts:
                        response_text = gemini_parts[0].get("text", response_text)
            else:
                error_message = truncate_text(response_text, 2000)
        except (ValueError, KeyError, TypeError):
            if not response.ok:
                error_message = truncate_text(response_text, 2000)

        self.env["bo.ai.api.log"].log_call(
            agent,
            call_type=call_type,
            model_used=model,
            http_status=status_code,
            tokens_used=tokens_used,
            estimated_cost=estimated_cost,
            duration_ms=duration_ms,
            res_model=res_model,
            res_id=res_id,
            request_summary=request_summary,
            response_summary=response_text,
            error_message=error_message,
        )

        if status_code in (402, 429):
            if status_code == 429:
                raise UserError(_("Gemini API quota exceeded. Try again later or upgrade your plan."))
            raise UserError(_("Gemini API payment required. Check your Google Cloud billing."))

        if not response.ok:
            raise UserError(
                _("Gemini API error (%s): %s") % (status_code, truncate_text(response_text, 500))
            )

        return response_text
