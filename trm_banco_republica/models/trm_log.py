# -*- coding: utf-8 -*-
from odoo import models, fields


class TrmApiLog(models.Model):
    _name = 'trm.api.log'
    _description = 'Log de consumo TRM desde API'

    trm_date = fields.Date(string='Fecha TRM')
    trm_value = fields.Float(string='Valor TRM')
    status = fields.Selection([
        ('success', 'Éxito'),
        ('error', 'Error')
    ], string='Estado')
    message = fields.Text(string='Mensaje')
    create_date = fields.Datetime(string='Fecha de Registro', readonly=True)
    user_id = fields.Many2one('res.users', string='Usuario', default=lambda self: self.env.user)
