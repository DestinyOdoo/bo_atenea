# -*- coding: utf-8 -*-
from odoo import models, fields, _


class HrNovelty(models.Model):
    _inherit = 'hr.novelty'

    access_url = fields.Char(
        'Portal Access URL',
        compute='_compute_access_url',
        help='URL de acceso al portal para esta ausencia'
    )

    def _compute_access_url(self):
        """Genera la URL de acceso al portal para cada ausencia"""
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for novelty in self:
            if novelty.id:
                novelty.access_url = '%s/my/novedades/%s' % (base_url, novelty.id)
            else:
                novelty.access_url = '#'

    def _get_report_base_filename(self):
        """Nombre base para reportes"""
        self.ensure_one()
        return 'Novedad-%s' % (self.name or 'sin-nombre')