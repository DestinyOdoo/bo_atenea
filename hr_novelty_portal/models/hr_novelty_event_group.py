# -*- coding: utf-8 -*-

from odoo import fields, models


class HrNoveltyEventGroup(models.Model):
    _name = 'hr.novelty.event.group'
    _description = 'Grupo permitido para eventos de novedad'

    name = fields.Char(string='Nombre', required=True)
    active = fields.Boolean(default=True)
    description = fields.Text(string='Descripción')
