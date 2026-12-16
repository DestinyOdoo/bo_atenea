# -*- coding: utf-8 -*-

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Stage = env['hr.recruitment.stage']
    if hasattr(Stage, '_bo_hiring_reorder_late_funnel_stages'):
        Stage._bo_hiring_reorder_late_funnel_stages()
