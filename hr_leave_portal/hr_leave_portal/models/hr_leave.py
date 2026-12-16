# -*- coding: utf-8 -*-
from odoo import models, fields, _


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    access_url = fields.Char(
        'Portal Access URL',
        compute='_compute_access_url',
        help='URL de acceso al portal para esta ausencia'
    )

    def _compute_access_url(self):
        """Genera la URL de acceso al portal para cada ausencia"""
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for leave in self:
            if leave.id:
                leave.access_url = '%s/my/ausencias/%s' % (base_url, leave.id)
            else:
                leave.access_url = '#'

    def _get_report_base_filename(self):
        """Nombre base para reportes"""
        self.ensure_one()
        return 'Ausencia-%s' % (self.name or 'sin-nombre')