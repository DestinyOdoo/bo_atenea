# -*- coding: utf-8 -*-
from odoo import api, models, fields, _
from odoo.exceptions import ValidationError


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

    def _check_annual_event_limit(self, vals):
        """Valida límite anual del evento antes de crear la novedad."""
        event_id = vals.get('event_id')
        employee_id = vals.get('employee_id')
        if not event_id or not employee_id:
            return
        event = self.env['hr.novelty.event'].browse(event_id)
        employee = self.env['hr.employee'].browse(employee_id)
        if event.is_annual_limit_reached(employee):
            raise ValidationError(
                _('Ya llegaste al límite de permisos para este evento')
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_annual_event_limit(vals)
        return super().create(vals_list)