# -*- coding: utf-8 -*-

from odoo import fields, models


class BoWsGoogleDeactivationTrace(models.Model):
    _name = 'bo.ws.google.deactivation.trace'
    _description = 'Traza solicitud baja Gmail'
    _order = 'create_date desc, id desc'

    request_id = fields.Many2one(
        'bo.ws.google.deactivation.request',
        string='Solicitud',
        required=True,
        ondelete='cascade',
    )
    action = fields.Selection(
        [
            ('created', 'Creada'),
            ('submitted', 'Enviada'),
            ('password_locked', 'Contraseña bloqueada'),
            ('approved', 'Aprobada'),
            ('rejected', 'Rechazada'),
            ('backup', 'Backup generado'),
            ('suspended', 'Cuenta suspendida'),
            ('archived', 'Archivada en Odoo'),
            ('deleted', 'Cuenta eliminada en Google'),
            ('email_sent', 'Correo enviado'),
            ('cancelled', 'Cancelada'),
        ],
        string='Acción',
        required=True,
        ondelete={
            'created': 'cascade',
            'submitted': 'cascade',
            'password_locked': 'cascade',
            'approved': 'cascade',
            'rejected': 'cascade',
            'backup': 'cascade',
            'suspended': 'cascade',
            'archived': 'cascade',
            'deleted': 'cascade',
            'email_sent': 'cascade',
            'cancelled': 'cascade',
        },
    )
    user_id = fields.Many2one('res.users', string='Usuario')
    detail = fields.Text(string='Detalle')
