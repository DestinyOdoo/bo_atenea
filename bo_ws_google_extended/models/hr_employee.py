# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .bo_ws_google_api_client import BoWsGoogleApiClientExtended


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    gmail_notified_group_ids = fields.Many2many(
        'bo.ws.google.group',
        'hr_employee_gmail_notified_group_rel',
        'employee_id',
        'group_id',
        string='Grupos Gmail notificados',
        copy=False,
        help='Grupos ya sincronizados y notificados por correo.',
    )
    ws_google_personal_email = fields.Char(
        string='Correo personal (notificaciones)',
        compute='_compute_ws_google_personal_email',
        store=True,
    )
    gmail_deactivation_request_count = fields.Integer(
        compute='_compute_gmail_deactivation_request_count',
    )

    @api.depends(
        'private_email',
        'work_contact_id',
        'work_contact_id.email',
    )
    def _compute_ws_google_personal_email(self):
        for employee in self:
            email = False
            if (
                'address_home_id' in employee._fields
                and employee.address_home_id
                and employee.address_home_id.email
            ):
                email = employee.address_home_id.email.strip()
            elif employee.private_email:
                email = employee.private_email.strip()
            elif employee.work_contact_id and employee.work_contact_id.email:
                email = employee.work_contact_id.email.strip()
            employee.ws_google_personal_email = email or False

    def _compute_gmail_deactivation_request_count(self):
        Request = self.env['bo.ws.google.deactivation.request']
        for employee in self:
            employee.gmail_deactivation_request_count = Request.search_count([
                ('employee_id', '=', employee.id),
            ])

    def _get_ws_client(self):
        return BoWsGoogleApiClientExtended(self.env)

    def _get_personal_email_for_notification(self):
        self.ensure_one()
        email = self.ws_google_personal_email
        if not email:
            raise UserError(_(
                'El empleado %s no tiene correo personal configurado '
                '(Correo privado o contacto de trabajo).'
            ) % self.name)
        return email

    def _get_mail_template_from_config(self, param_key, xml_id):
        template_id = self.env['ir.config_parameter'].sudo().get_param(param_key)
        template = self.env['mail.template']
        if template_id and template_id.isdigit():
            template = template.browse(int(template_id)).exists()
        if not template:
            template = self.env.ref(xml_id, raise_if_not_found=False)
        return template

    def _send_ws_google_mail(self, template, extra_context=None):
        self.ensure_one()
        if not template:
            return False
        self._get_personal_email_for_notification()
        ctx = dict(self.env.context, **(extra_context or {}))
        template.with_context(ctx).send_mail(
            self.id,
            force_send=True,
            email_layout_xmlid='mail.mail_notification_light',
        )
        return True

    def action_create_gmail_user(self):
        for employee in self:
            if not employee.work_email:
                raise UserError(_('El empleado debe tener configurado un Correo de Trabajo.'))
            if employee.gmail_account_created:
                raise UserError(_('Este empleado ya tiene una cuenta Gmail vinculada.'))

            given_name, family_name = employee._split_employee_name(employee.name)
            password = employee._generate_temp_password()
            client = employee._get_ws_client()
            result = client.create_user(employee, given_name, family_name, password)
            employee.write({
                'gmail_user_id': result.get('id'),
                'gmail_account_created': True,
                'gmail_status': 'active',
            })
            template = employee._get_mail_template_from_config(
                'bo_ws_google_extended.mail_template_account_created_id',
                'bo_ws_google_extended.mail_template_gmail_account_created',
            )
            if template:
                employee._send_ws_google_mail(
                    template,
                    extra_context={'temp_password': password},
                )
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
            template = employee._get_mail_template_from_config(
                'bo_ws_google_extended.mail_template_group_assigned_id',
                'bo_ws_google_extended.mail_template_gmail_group_assigned',
            )
            newly_notified = employee.gmail_notified_group_ids
            for group in employee.gmail_group_ids:
                added = client.add_member_to_group(employee, group)
                if added and group not in newly_notified:
                    if template:
                        employee._send_ws_google_mail(
                            template,
                            extra_context={
                                'group_name': group.name,
                                'group_email': group.email,
                            },
                        )
                    newly_notified |= group
            employee.gmail_notified_group_ids = newly_notified
        return True

    def action_request_gmail_deactivation(self):
        self.ensure_one()
        if not self.gmail_user_id or self.gmail_status != 'active':
            raise UserError(_('El empleado no tiene una cuenta Gmail activa para dar de baja.'))
        pending = self.env['bo.ws.google.deactivation.request'].search([
            ('employee_id', '=', self.id),
            ('state', 'in', ['draft', 'submitted']),
        ], limit=1)
        if pending:
            raise UserError(_(
                'Ya existe una solicitud pendiente (%s) para este empleado.'
            ) % pending.name)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Solicitud de baja Gmail'),
            'res_model': 'bo.ws.google.deactivation.request.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_employee_id': self.id},
        }

    def action_view_gmail_deactivation_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Solicitudes de baja Gmail'),
            'res_model': 'bo.ws.google.deactivation.request',
            'view_mode': 'tree,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }
