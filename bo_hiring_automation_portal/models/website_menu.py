# -*- coding: utf-8 -*-

from odoo import models

HIRING_PORTAL_URL = '/my/hiring-requests'
GROUP_HIRING_PORTAL = 'bo_hiring_automation_portal.group_bo_hiring_portal'


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    def _compute_visible(self):
        super()._compute_visible()
        user = self.env.user
        allowed = False
        if user and not user._is_public() and user.has_group(GROUP_HIRING_PORTAL):
            allowed = bool(self.env['hr.novelty.event'].sudo().search_count([
                ('is_recruitment', '=', True),
                ('portal_allowed_user_ids', 'in', user.id),
            ]))
        for menu in self:
            if not menu.is_visible:
                continue
            url = menu.url or ''
            page_url = menu.page_id.sudo().url if menu.page_id else ''
            if HIRING_PORTAL_URL in url or HIRING_PORTAL_URL in (page_url or ''):
                menu.is_visible = allowed
