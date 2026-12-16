# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Re-apply Oferta → Contratación → Onboarding stage order after upgrades."""
    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    Stage = env['hr.recruitment.stage']
    if hasattr(Stage, '_bo_hiring_reorder_late_funnel_stages'):
        Stage._bo_hiring_reorder_late_funnel_stages()
