# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID


def post_init_hook(cr, registry):
    """Migra la configuración antigua (token/usuario únicos) a un proceso API."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["crm.lead.api.mixin"].migrate_legacy_config_to_process()
