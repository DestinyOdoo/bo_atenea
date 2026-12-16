# -*- coding: utf-8 -*-
from . import models
from .security import security
from . import utils

def post_init_hook(cr, registry):
    """Hook que se ejecuta después de instalar el módulo"""
    from odoo.api import Environment
    
    env = Environment(cr, 1, {})
    
    # Realizar validación inicial de la licencia
    try:
        security.validate_license_on_install(env)
    except Exception as e:
        # Log del error pero permitir instalación (en producción podría bloquearse)
        import logging
        _logger = logging.getLogger(__name__)
        _logger.error(f'Error en validación de licencia durante instalación: {str(e)}')