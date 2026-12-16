# -*- coding: utf-8 -*-
import json
import logging
import threading

from odoo import models
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)

# Thread-local para transportar el 'result' de la Server Action al controller
_tls = threading.local()


def _set_webhook_result(value):
    _tls.webhook_result = value


def _get_webhook_result(default=None):
    return getattr(_tls, "webhook_result", default)


def _clear_webhook_result():
    if hasattr(_tls, "webhook_result"):
        delattr(_tls, "webhook_result")


class IrActionsServer(models.Model):
    _inherit = "ir.actions.server"

    def _get_eval_context(self, action=None):
        """Inyecta 'result' en el eval_context para acciones de código."""
        ctx = super()._get_eval_context(action=action)
        if action and action.state == "code":
            ctx.setdefault("result", None)  # el usuario puede asignar 'result = {...}'
        return ctx

    def _run_action_code_multi(self, eval_context=None):
        """
        Ejecuta el código y captura la variable 'result' que asigne el usuario.
        - Si viene del endpoint JSON (context flag), el controller leerá el thread-local.
        - Si NO, dejamos traza en log (comportamiento informativo).
        """
        _clear_webhook_result()

        if eval_context is None:
            eval_context = self._get_eval_context(action=self)

        code = (self.code or "").strip()
        safe_eval(code, eval_context, mode="exec", nocopy=True, filename=str(self))

        result = eval_context.get("result", None)
        _set_webhook_result(result)

        if not self.env.context.get("from_json_webhook"):
            try:
                preview = json.dumps(result, ensure_ascii=False) if result is not None else "null"
            except Exception:
                preview = "<non-serializable>"
            _logger.info("Server Action result (no-webhook): %s", preview)

        # Mantener contrato estándar: retornar 'action' si el usuario la define
        return eval_context.get("action")
