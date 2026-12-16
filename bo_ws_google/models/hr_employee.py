# -*- coding: utf-8 -*-

import secrets
import string

from odoo import _, fields, models
from odoo.exceptions import UserError

from .bo_ws_google_api_client import BoWsGoogleApiClient


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    gmail_account_created = fields.Boolean(
        string='Cuenta Gmail Creada',
        default=False,
        readonly=True,
        copy=False,
    )
    gmail_user_id = fields.Char(
        string='Google User ID',
        readonly=True,
        copy=False,
    )
    gmail_status = fields.Selection(
        [
            ('not_created', 'Sin Cuenta'),
            ('active', 'Activo'),
            ('suspended', 'Inactivo/Suspendido'),
        ],
        string='Estado en Gmail',
        default='not_created',
        readonly=True,
        copy=False,
        ondelete={
            'not_created': 'set default',
            'active': 'set default',
            'suspended': 'set default',
        },
    )
    gmail_group_ids = fields.Many2many(
        'bo.ws.google.group',
        'hr_employee_gmail_group_rel',
        'employee_id',
        'group_id',
        string='Grupos de Gmail',
    )

    @staticmethod
    def _split_employee_name(name):
        parts = (name or '').strip().split(' ', 1)
        given_name = parts[0] if parts and parts[0] else 'N/A'
        family_name = parts[1] if len(parts) > 1 else 'N/A'
        return given_name, family_name

    @staticmethod
    def _generate_temp_password(length=16):
        alphabet = string.ascii_letters + string.digits + '!@#$%&*'
        return ''.join(secrets.choice(alphabet) for _ in range(length))

    def _get_ws_client(self):
        return BoWsGoogleApiClient(self.env)

    def action_create_gmail_user(self):
        for employee in self:
            if not employee.work_email:
                raise UserError(_('El empleado debe tener configurado un Correo de Trabajo.'))
            if employee.gmail_account_created:
                raise UserError(_('Este empleado ya tiene una cuenta Gmail vinculada.'))

            given_name, family_name = self._split_employee_name(employee.name)
            password = self._generate_temp_password()
            client = employee._get_ws_client()
            result = client.create_user(employee, given_name, family_name, password)
            employee.write({
                'gmail_user_id': result.get('id'),
                'gmail_account_created': True,
                'gmail_status': 'active',
            })
        return True

    def action_inactivate_gmail_user(self):
        for employee in self:
            if not employee.gmail_user_id:
                raise UserError(_('Este empleado no tiene una cuenta de Gmail vinculada.'))
            employee._get_ws_client().suspend_user(employee)
            employee.gmail_status = 'suspended'
        return True

    def action_reactivate_gmail_user(self):
        for employee in self:
            if not employee.gmail_user_id:
                raise UserError(_('Este empleado no tiene una cuenta de Gmail vinculada.'))
            employee._get_ws_client().reactivate_user(employee)
            employee.gmail_status = 'active'
        return True

    def action_sync_gmail_groups(self):
        for employee in self:
            if not employee.gmail_user_id or not employee.work_email:
                raise UserError(_(
                    'El empleado debe estar creado en Google y tener un correo válido.'
                ))
            if not employee.gmail_group_ids:
                raise UserError(_('Asigne al menos un grupo de Gmail antes de sincronizar.'))

            client = employee._get_ws_client()
            for group in employee.gmail_group_ids:
                client.add_member_to_group(employee, group)
        return True
