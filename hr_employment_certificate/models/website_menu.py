# -*- coding: utf-8 -*-

from odoo import models

CERTIFICATE_PORTAL_URL = '/my/certificado-laboral'
GROUP_CERTIFICATE_PORTAL = 'hr_employment_certificate.group_hr_employment_certificate_portal'


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    def _compute_visible(self):
        super()._compute_visible()
        for menu in self:
            if not menu.is_visible:
                continue
            # Ocultar menú certificado laboral si el usuario no tiene permiso
            if CERTIFICATE_PORTAL_URL in (menu.url or '') or (
                menu.page_id and CERTIFICATE_PORTAL_URL in (menu.page_id.sudo().url or '')
            ):
                if not menu.user_has_groups(GROUP_CERTIFICATE_PORTAL) and not self.env.user._is_internal():
                    menu.is_visible = False
