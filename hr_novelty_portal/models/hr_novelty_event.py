# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class HrNoveltyEvent(models.Model):
    _inherit = 'hr.novelty.event'

    annual_limit_enabled = fields.Boolean(
        string='Límite anual',
        default=False,
        tracking=True,
        help='Si está activo, limita cuántas novedades de este evento puede solicitar '
             'el empleado por año calendario desde el portal.',
    )
    annual_limit_count = fields.Integer(
        string='Cantidad permitida al año',
        tracking=True,
        help='Número máximo de novedades de este evento que un empleado puede solicitar '
             'en el año calendario actual.',
    )
    not_cumulative = fields.Boolean(
        string='No acumulable',
        default=False,
        tracking=True,
        help='Si está activo, se informa en el portal que este tipo de evento no es acumulable.',
    )
    min_advance_days = fields.Integer(
        string='Días mínimos de anticipación',
        default=0,
        tracking=True,
        help='Si es mayor a 0, la fecha de inicio de la solicitud en el portal debe '
             'respetar al menos esta cantidad de días de anticipación. Si es 0, '
             'no aplica restricción de anticipación.',
    )
    restrict_by_group = fields.Boolean(
        string='Restringir por grupo',
        default=False,
        tracking=True,
        help='Si está activo, el evento solo se mostrará en el portal a empleados cuyo grupo asignado esté en la lista de grupos permitidos.',
    )
    allowed_event_group_ids = fields.Many2many(
        comodel_name='hr.novelty.event.group',
        relation='hr_novelty_event_allowed_group_rel',
        column1='event_id',
        column2='group_id',
        string='Grupos permitidos',
        help='Grupos de empleados que pueden ver y seleccionar este evento en el portal.',
    )

    @api.constrains('annual_limit_enabled', 'annual_limit_count')
    def _check_annual_limit_count(self):
        for event in self:
            if event.annual_limit_enabled and (not event.annual_limit_count or event.annual_limit_count <= 0):
                raise ValidationError(
                    _('Debe indicar una cantidad mayor a cero cuando el límite anual está activo.')
                )

    def _get_annual_period_bounds(self):
        """Return (start_datetime_str, end_datetime_str) for the current calendar year."""
        today = fields.Date.today()
        year = today.year
        return (
            f'{year}-01-01 00:00:00',
            f'{year}-12-31 23:59:59',
        )

    def get_employee_annual_novelty_count(self, employee):
        """Count non-cancelled/rejected novelties of this event for the employee in the current year."""
        self.ensure_one()
        if not employee:
            return 0
        period_start, period_end = self._get_annual_period_bounds()
        return self.env['hr.novelty'].sudo().search_count([
            ('employee_id', '=', employee.id),
            ('event_id', '=', self.id),
            ('state', 'not in', ('cancel', 'rejected')),
            ('start_date', '>=', period_start),
            ('start_date', '<=', period_end),
        ])

    def is_annual_limit_reached(self, employee):
        self.ensure_one()
        if not self.annual_limit_enabled or not self.annual_limit_count:
            return False
        return self.get_employee_annual_novelty_count(employee) >= self.annual_limit_count
