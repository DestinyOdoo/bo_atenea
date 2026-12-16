# -*- coding: utf-8 -*-
from . import models
from .security import security
import logging

_logger = logging.getLogger(__name__)

def post_init_hook(env):
    """Hook que se ejecuta después de instalar el módulo"""
    # Validar primero (limpia caché de licencia y consulta al servidor); luego bearer.
    try:
        security.validate_license_on_install(env)
        security.ensure_bearer_token(env)
    except Exception as e:
        # Log del error pero permitir instalación (en producción podría bloquearse)
        _logger.warning('Error en post_init_hook de bo_license_client: %s', str(e))


def uninstall_hook(env):
    """Quita caché local para que una reinstalación no herede licencia revocada o inexistente."""
    try:
        security.clear_stored_license_data(env, include_bearer=True)
    except Exception as e:
        _logger.warning('Error en uninstall_hook de bo_license_client: %s', str(e))