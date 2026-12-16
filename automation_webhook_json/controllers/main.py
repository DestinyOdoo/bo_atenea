# -*- coding: utf-8 -*-
import json
import logging

from odoo import http
from odoo.http import request
from odoo.addons.base_automation.models.base_automation import get_webhook_request_payload
from odoo.addons.automation_webhook_json.models.ir_actions_server import (
    _get_webhook_result, _clear_webhook_result
)

_logger = logging.getLogger(__name__)

IR_LOG_LEVELS = {
    'DEBUG': 'DEBUG', 'INFO': 'INFO', 'WARNING': 'WARNING', 'ERROR': 'ERROR', 'CRITICAL': 'CRITICAL',
}

def _irlog(message, *, level='INFO', func='webhook', rule=None, line=0):
    try:
        msg_txt = message if isinstance(message, str) else json.dumps(message, ensure_ascii=False)
    except Exception:
        msg_txt = str(message)

    lvl = getattr(logging, level, logging.INFO)
    _logger.log(lvl, "[%s] %s", func, msg_txt)

    try:
        vals = {
            'name': 'automation_webhook_json',
            'type': 'server',
            'level': IR_LOG_LEVELS.get(level, 'INFO'),
            'message': msg_txt,
            'path': 'automation_webhook_json.controllers',
            'func': func,
            'line': str(line),
            'dbname': request.env.cr.dbname,
        }
        if rule:
            vals['webhook_rule_id'] = rule.id
        request.env['ir.logging'].sudo().create(vals)
    except Exception:
        _logger.exception("Fallo escribiendo en ir.logging")


# -------------------------
#  AUTENTICACIÓN FLEXIBLE
# -------------------------
def _extract_token_and_scope(payload):
    """Lee token (Bearer o X-Api-Key) y scope (header o payload)."""
    headers = request.httprequest.headers
    auth_hdr = headers.get('Authorization', '')
    bearer = None
    if auth_hdr and auth_hdr.lower().startswith('bearer '):
        bearer = auth_hdr.split(' ', 1)[1].strip()

    x_api = headers.get('X-Api-Key')
    token = bearer or (x_api.strip() if x_api else None)

    scope = headers.get('X-Api-Scope') or payload.get('scope')
    if scope:
        scope = str(scope).strip()
    return token, scope


def _check_api_key_with_scope_variants(M, token, scope):
    """
    Intenta validar usando _check_credentials(scope=..., key=...).
    - Si scope viene None, prueba una lista de scopes comunes.
    - Retorna True si cualquiera valida.
    """
    # Lista de scopes a probar si no vino uno explícito
    candidate_scopes = [scope] if scope else ["rpc", "all", "odoo"]

    for sc in candidate_scopes:
        try:
            if hasattr(M, '_check_credentials'):
                if M._check_credentials(scope=sc, key=token):
                    return True
        except TypeError as te:
            # Firma distinta → no es esta variante
            _irlog({'auth': 'bearer', 'error': str(te)}, level='WARNING', func='auth')
            break  # pasamos a otras variantes
        except Exception as e:
            _irlog({'auth': 'bearer', 'scope': sc, 'error': str(e)}, level='WARNING', func='auth')
    return False


def _check_api_key_flexible(token: str, scope: str = None) -> bool:
    """
    Valida API Key en 'res.users.apikeys' (plural).
    Prioriza la firma con keywords (scope/key). Si falta scope, prueba variantes comunes.
    """
    if not token:
        return False

    try:
        M = request.env['res.users.apikeys'].sudo()
    except Exception as e:
        _irlog({'auth': 'apikey', 'error': f"Modelo no disponible: {e}"}, level='WARNING', func='auth')
        return False

    ok = False
    # 1) _check_credentials(scope=..., key=...)
    ok = _check_api_key_with_scope_variants(M, token, scope)
    if ok:
        return True

    # 2) _check_api_key(token)
    try:
        if hasattr(M, '_check_api_key'):
            ok = bool(M._check_api_key(token))
            if ok:
                return True
    except Exception as e:
        _irlog({'auth': 'bearer', 'error': str(e)}, level='WARNING', func='auth')

    # 3) authenticate(...)
    try:
        if hasattr(M, 'authenticate'):
            try:
                ok = bool(M.authenticate(token))
            except TypeError:
                ok = bool(M.authenticate(key=token))
            if ok:
                return True
    except Exception as e:
        _irlog({'auth': 'bearer', 'error': str(e)}, level='WARNING', func='auth')

    # 4) _find_by_key(token)
    try:
        if hasattr(M, '_find_by_key'):
            ok = bool(M._find_by_key(token))
            if ok:
                return True
    except Exception as e:
        _irlog({'auth': 'bearer', 'error': str(e)}, level='WARNING', func='auth')

    return False


class AutomationWebhookJsonController(http.Controller):

    @http.route(
        [
            '/web/hook/json/<string:rule_uuid>',   # ruta JSON explícita
            '/web/hook/<string:rule_uuid>',        # alias sin /json/
        ],
        type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False,
    )
    def call_webhook_http_json(self, rule_uuid, **_kwargs):
        payload = get_webhook_request_payload() or {}

        # -------- Auth (API Key o secret; cualquiera que valide = OK) --------
        token, scope = _extract_token_and_scope(payload)
        has_valid_token = False
        if token:
            has_valid_token = _check_api_key_flexible(token, scope=scope)
            if not has_valid_token:
                _irlog("API Key inválida o método de verificación no disponible.", level='WARNING', func='auth')

        has_valid_secret = False
        secret_cfg = request.env['ir.config_parameter'].sudo().get_param('automation_webhook.secret')
        if secret_cfg and (payload.get('secret') == secret_cfg):
            has_valid_secret = True

        if not (has_valid_token or has_valid_secret):
            status = 401 if token else 403
            msg = "Invalid API key" if token else "Forbidden"
            if not token and secret_cfg and payload.get('secret') != secret_cfg:
                _irlog("Token (secret) inválido.", level='WARNING', func='auth')
            elif not token and not secret_cfg:
                _irlog("automation_webhook.secret NO configurado. Bloqueando.", level='ERROR', func='auth')
                return request.make_json_response({"status": "error", "message": "Server misconfigured"}, status=500)
            return request.make_json_response({"status": "error", "message": msg}, status=status)

        # -------- Resolver regla --------
        rule = request.env['base.automation'].sudo().search([('webhook_uuid', '=', rule_uuid)], limit=1)
        if not rule:
            _irlog({'uuid': rule_uuid, 'error': 'Automation rule not found'}, level='ERROR', func='resolve_rule')
            return request.make_json_response({"status": "error", "message": "Webhook not found."}, status=404)

        _irlog({'hit_uuid': rule_uuid, 'payload': payload}, level='INFO', func='hit', rule=rule)

        # -------- Ejecutar la automation --------
        try:
            _clear_webhook_result()
            rule.with_context(from_json_webhook=True)._execute_webhook(payload)
        except Exception as exc:
            _irlog({'uuid': rule_uuid, 'exception': str(exc)}, level='ERROR', func='execute', rule=rule)
            _logger.exception("Automation webhook failed")
            return request.make_json_response({"status": "error", "message": "Internal Server Error"}, status=500)

        result = _get_webhook_result()

        # -------- Responder --------
        if result is None:
            _irlog({'uuid': rule_uuid, 'result': None}, level='INFO', func='respond', rule=rule)
            return request.make_json_response({}, status=204)

        try:
            preview = json.dumps(list(result.keys()) if isinstance(result, dict) else result, ensure_ascii=False)
        except Exception:
            preview = f"<non-serializable type={type(result)}>"

        _irlog({'uuid': rule_uuid, 'result_preview': preview}, level='INFO', func='respond', rule=rule)
        return request.make_json_response(result, status=200)
