# -*- coding: utf-8 -*-

from odoo import api, fields, models

from .gemini_utils import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_API_KEY_PARAM,
    GEMINI_MODEL_PARAM,
    GEMINI_TIMEOUT_PARAM,
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    bo_ai_gemini_api_key = fields.Char(
        string="Gemini API Key",
        config_parameter=GEMINI_API_KEY_PARAM,
    )
    bo_ai_gemini_model = fields.Selection(
        selection="_selection_bo_ai_gemini_model",
        string="Default Gemini model",
        default=DEFAULT_GEMINI_MODEL,
    )
    bo_ai_gemini_timeout = fields.Integer(
        string="Gemini timeout (seconds)",
        default=120,
        config_parameter=GEMINI_TIMEOUT_PARAM,
    )

    @api.model
    def _selection_bo_ai_gemini_model(self):
        GeminiModel = self.env["bo.ai.gemini.model"].sudo()
        GeminiModel._ensure_seed_models()
        return GeminiModel.get_selection()

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env["ir.config_parameter"].sudo()
        GeminiModel = self.env["bo.ai.gemini.model"].sudo()
        GeminiModel._ensure_seed_models()
        stored_model = params.get_param(GEMINI_MODEL_PARAM)
        resolved_model = GeminiModel.resolve_stored_model(stored_model)
        if stored_model != resolved_model:
            params.set_param(GEMINI_MODEL_PARAM, resolved_model)
        res.update(bo_ai_gemini_model=resolved_model)
        return res

    def set_values(self):
        super().set_values()
        GeminiModel = self.env["bo.ai.gemini.model"].sudo()
        self.env["ir.config_parameter"].sudo().set_param(
            GEMINI_MODEL_PARAM,
            GeminiModel.resolve_stored_model(self.bo_ai_gemini_model),
        )

    def action_sync_gemini_models(self):
        """Settings button: refresh catalog from Google listModels."""
        self.ensure_one()
        if self.bo_ai_gemini_api_key:
            self.env["ir.config_parameter"].sudo().set_param(
                GEMINI_API_KEY_PARAM,
                self.bo_ai_gemini_api_key.strip(),
            )
        return self.env["bo.ai.gemini.model"].action_sync_from_api()

    def action_open_gemini_models(self):
        self.ensure_one()
        self.env["bo.ai.gemini.model"]._ensure_seed_models()
        return {
            "type": "ir.actions.act_window",
            "name": "Gemini Models",
            "res_model": "bo.ai.gemini.model",
            "view_mode": "tree,form",
            "target": "current",
        }
