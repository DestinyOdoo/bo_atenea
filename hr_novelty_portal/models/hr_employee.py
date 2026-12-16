# -*- coding: utf-8 -*-

from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    event_group_id = fields.Many2one(
        comodel_name='hr.novelty.event.group',
        string='Grupo para eventos',
        help='Grupo del empleado para determinar qué eventos de novedad puede ver en el portal (cuando el evento tiene restricción por grupo).',
    )
    contact_notification_id = fields.Many2one(
        comodel_name='res.partner',
        string='Notification contact',
        help='Partner contact for notifications.',
    )
