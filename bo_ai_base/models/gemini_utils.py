# -*- coding: utf-8 -*-

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEPRECATED_GEMINI_MODELS = {
    "gemini-1.5-flash": DEFAULT_GEMINI_MODEL,
    "gemini-1.5-flash-8b": "gemini-3.5-flash-lite",
    "gemini-2.0-flash": DEFAULT_GEMINI_MODEL,
    "gemini-2.0-flash-lite": "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite": "gemini-3.5-flash-lite",
}
FALLBACK_GEMINI_MODEL_SELECTION = [
    ("gemini-2.5-flash", "Google Gemini 2.5 Flash"),
    ("gemini-3.5-flash-lite", "Google Gemini 3.5 Flash Lite"),
    ("gemini-3.5-flash", "Google Gemini 3.5 Flash"),
]
# Backward-compatible alias used by agents/settings before catalog sync.
GEMINI_MODEL_SELECTION = FALLBACK_GEMINI_MODEL_SELECTION
VALID_GEMINI_MODELS = {value for value, _label in FALLBACK_GEMINI_MODEL_SELECTION}

GEMINI_API_KEY_PARAM = "bo_ai_base.gemini_api_key"
GEMINI_MODEL_PARAM = "bo_ai_base.gemini_model"
GEMINI_TIMEOUT_PARAM = "bo_ai_base.gemini_timeout"


def resolve_gemini_model(stored_model, valid_models=None):
    """Return a supported Gemini model id, migrating deprecated values."""
    if not stored_model:
        return DEFAULT_GEMINI_MODEL
    model = stored_model.strip()
    model = DEPRECATED_GEMINI_MODELS.get(model, model)
    allowed = set(valid_models) if valid_models else VALID_GEMINI_MODELS
    if model in allowed:
        return model
    if DEFAULT_GEMINI_MODEL in allowed:
        return DEFAULT_GEMINI_MODEL
    if allowed:
        return sorted(allowed)[0]
    return DEFAULT_GEMINI_MODEL


def sanitize_api_key_for_log(api_key):
    if not api_key:
        return ""
    key = api_key.strip()
    if len(key) <= 8:
        return "***"
    return "%s***%s" % (key[:4], key[-4:])


def truncate_text(text, max_len=5000):
    if not text:
        return ""
    text = str(text)
    if len(text) <= max_len:
        return text
    return "%s\n... [truncated, total %s chars]" % (text[: max_len - 80], len(text))
