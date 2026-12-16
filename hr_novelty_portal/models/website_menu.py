# -*- coding: utf-8 -*-

from odoo import models

NOVELTY_PORTAL_URL = '/my/novedades'
GROUP_NOVELTY_PORTAL = 'hr_novelty_portal.group_hr_novelty_portal'


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    def _compute_visible(self):
        super()._compute_visible()
        for menu in self:
            if not menu.is_visible:
                continue
            if NOVELTY_PORTAL_URL in (menu.url or '') or (
                menu.page_id and NOVELTY_PORTAL_URL in (menu.page_id.sudo().url or '')
            ):
                if not menu.user_has_groups(GROUP_NOVELTY_PORTAL) and not self.env.user._is_internal():
                    menu.is_visible = False
