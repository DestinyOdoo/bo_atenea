# -*- coding: utf-8 -*-

import logging

from odoo.addons.bo_license_client.security import security

_logger = logging.getLogger(__name__)

# Commit every N modules to avoid long transaction / cursor issues
_COMMIT_EVERY = 15


def post_init_hook(env):
    """
    After module install: load models for all installed modules.
    Populates bo.ia.mp.module.model.info (including sample_data_json) for
    each ir.module.module. Commits periodically to avoid cursor/connection
    timeouts.
    """
    security.ensure_token_ia_bo(env)
    modules = env["ir.module.module"].search([("state", "=", "installed")])
    total = len(modules)
    loaded = 0
    ModelInfo = env["bo.ia.mp.module.model.info"]
    for i, module in enumerate(modules, 1):
        try:
            module.action_load_models()
            model_infos = ModelInfo.search([("module_id", "=", module.id)])
            if model_infos:
                model_infos.action_load_sample_data()
            loaded += 1
        except Exception as e:
            env.cr.rollback()
            env.invalidate_all()
            _logger.warning(
                "bo_ia_mp: Could not load models for module %s: %s",
                module.name,
                str(e),
            )
        # Periodic commit to avoid long transaction
        if i % _COMMIT_EVERY == 0:
            env.cr.commit()
            env.invalidate_all()
    env.cr.commit()
    _logger.info(
        "bo_ia_mp: Loaded models for %s/%s installed modules.", loaded, total
    )
