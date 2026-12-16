# -*- coding: utf-8 -*-

from odoo import fields, models


class HrNoveltyEvent(models.Model):
    _inherit = 'hr.novelty.event'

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
