# -*- coding: utf-8 -*-

import base64

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .bo_ws_google_api_client import BoWsGoogleApiClientExtended


class BoWsGoogleDeactivationRequest(models.Model):
    _name = 'bo.ws.google.deactivation.request'
    _description = 'Solicitud de baja Gmail'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(
        string='Referencia',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('Nuevo'),
    )
    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        ondelete='restrict',
        tracking=True,
    )
    work_email = fields.Char(
        related='employee_id.work_email',
        string='Correo Gmail',
        store=True,
        readonly=True,
    )
    ws_google_personal_email = fields.Char(
        related='employee_id.ws_google_personal_email',
        string='Correo personal',
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company,
        required=True,
    )
    requester_id = fields.Many2one(
        'res.users',
        string='Solicitante',
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    approver_id = fields.Many2one(
        'res.users',
        string='Aprobador',
        tracking=True,
        domain="[('share', '=', False)]",
    )
    state = fields.Selection(
        [
            ('draft', 'Borrador'),
            ('submitted', 'Pendiente aprobación'),
            ('approved', 'Aprobada'),
            ('rejected', 'Rechazada'),
            ('done', 'Ejecutada'),
            ('cancelled', 'Cancelada'),
        ],
        string='Estado',
        default='draft',
        required=True,
        tracking=True,
        ondelete={
            'draft': 'set default',
            'submitted': 'set default',
            'approved': 'set default',
            'rejected': 'set default',
            'done': 'set default',
            'cancelled': 'set default',
        },
    )
    deactivation_action = fields.Selection(
        [
            ('suspend', 'Suspender cuenta'),
            ('suspend_backup', 'Suspender y respaldar datos'),
            ('suspend_backup_delete', 'Respaldar, inactivar y archivar'),
        ],
        string='Acción al aprobar',
        required=True,
        default='suspend_backup',
        tracking=True,
        ondelete={
            'suspend': 'set default',
            'suspend_backup': 'set default',
            'suspend_backup_delete': 'set default',
        },
    )
    deactivation_action_label = fields.Char(
        compute='_compute_deactivation_action_label',
    )
    lock_password_on_submit = fields.Boolean(
        string='Bloquear contraseña al enviar',
        default=lambda self: self._default_lock_password_on_submit(),
        help='Genera una contraseña aleatoria en Google al enviar la solicitud.',
    )
    password_locked = fields.Boolean(
        string='Contraseña bloqueada',
        readonly=True,
        copy=False,
    )
    backup_done = fields.Boolean(
        string='Backup realizado',
        readonly=True,
        copy=False,
    )
    backup_attachment_id = fields.Many2one(
        'ir.attachment',
        string='Archivo backup',
        readonly=True,
        copy=False,
    )
    account_archived = fields.Boolean(
        string='Solicitud archivada',
        readonly=True,
        copy=False,
        help='La solicitud fue archivada en Odoo tras la ejecución; '
             'los datos del empleado y el historial se conservan.',
    )
    request_notes = fields.Text(string='Notas del solicitante')
    rejection_reason = fields.Text(string='Motivo de rechazo', tracking=True)
    trace_ids = fields.One2many(
        'bo.ws.google.deactivation.trace',
        'request_id',
        string='Trazabilidad',
        readonly=True,
    )
    active = fields.Boolean(default=True)

    @api.model
    def _default_lock_password_on_submit(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'bo_ws_google_extended.lock_password_on_submit', 'True'
        ) == 'True'

    @api.depends('deactivation_action')
    def _compute_deactivation_action_label(self):
        labels = dict(self._fields['deactivation_action'].selection)
        for request in self:
            request.deactivation_action_label = labels.get(
                request.deactivation_action, ''
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('Nuevo')) == _('Nuevo'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'bo.ws.google.deactivation.request'
                ) or _('Nuevo')
        records = super().create(vals_list)
        for record in records:
            record._add_trace('created', _('Solicitud creada.'))
        return records

    def _add_trace(self, action, detail):
        self.ensure_one()
        self.env['bo.ws.google.deactivation.trace'].sudo().create({
            'request_id': self.id,
            'action': action,
            'user_id': self.env.user.id,
            'detail': detail,
        })

    def _get_ws_client(self):
        return BoWsGoogleApiClientExtended(self.env)

    def _get_template(self, param_key, xml_id):
        template_id = self.env['ir.config_parameter'].sudo().get_param(param_key)
        template = self.env['mail.template']
        if template_id and template_id.isdigit():
            template = template.browse(int(template_id)).exists()
        if not template:
            template = self.env.ref(xml_id, raise_if_not_found=False)
        return template

    def _send_mail(self, param_key, xml_id, partner_ids=None, extra_context=None):
        self.ensure_one()
        template = self._get_template(param_key, xml_id)
        if not template:
            return False
        ctx = dict(self.env.context, **(extra_context or {}))
        template.with_context(ctx).send_mail(
            self.id,
            force_send=True,
            email_layout_xmlid='mail.mail_notification_light',
        )
        self._add_trace('email_sent', _('Correo enviado: %s') % template.name)
        return True

    def _ensure_employee_has_gmail(self):
        self.ensure_one()
        employee = self.employee_id
        if not employee.gmail_user_id or employee.gmail_status != 'active':
            raise UserError(_('El empleado no tiene una cuenta Gmail activa.'))

    def _ensure_no_pending_request(self):
        self.ensure_one()
        pending = self.search([
            ('employee_id', '=', self.employee_id.id),
            ('state', 'in', ['draft', 'submitted']),
            ('id', '!=', self.id),
        ], limit=1)
        if pending:
            raise UserError(_(
                'Ya existe una solicitud pendiente (%s) para este empleado.'
            ) % pending.name)

    def action_submit(self):
        for request in self:
            if request.state != 'draft':
                raise UserError(_('Solo se pueden enviar solicitudes en borrador.'))
            request._ensure_employee_has_gmail()
            request._ensure_no_pending_request()
            if not request.approver_id:
                default_approver_id = self.env['ir.config_parameter'].sudo().get_param(
                    'bo_ws_google_extended.default_approver_user_id'
                )
                if default_approver_id and default_approver_id.isdigit():
                    approver = self.env['res.users'].browse(int(default_approver_id)).exists()
                    if approver:
                        request.approver_id = approver
            if not request.approver_id:
                raise UserError(_('Debe indicar un aprobador para la solicitud.'))

            if request.lock_password_on_submit:
                password = request.employee_id._generate_temp_password()
                request._get_ws_client().update_password(
                    request.employee_id,
                    password,
                    True,
                )
                request.password_locked = True
                request._add_trace(
                    'password_locked',
                    _('Contraseña cambiada aleatoriamente en Google al enviar la solicitud.'),
                )

            request.state = 'submitted'
            request._add_trace('submitted', _('Solicitud enviada a aprobación.'))
            request._send_mail(
                'bo_ws_google_extended.mail_template_deactivation_request_id',
                'bo_ws_google_extended.mail_template_gmail_deactivation_request',
            )
            request.message_post(
                body=_('Solicitud enviada. Aprobador: %s') % request.approver_id.name,
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_approve(self):
        if not self.env.user.has_group('bo_ws_google.group_bo_ws_google_manager'):
            raise UserError(_('Solo un administrador de Workspace puede aprobar solicitudes.'))
        for request in self:
            if request.state != 'submitted':
                raise UserError(_('Solo se pueden aprobar solicitudes pendientes.'))
            request._ensure_employee_has_gmail()
            request.approver_id = self.env.user
            request.state = 'approved'
            request._add_trace('approved', _('Solicitud aprobada por %s.') % self.env.user.name)
            request._execute_deactivation()
            request.state = 'done'
            request._send_mail(
                'bo_ws_google_extended.mail_template_deactivation_approved_id',
                'bo_ws_google_extended.mail_template_gmail_deactivation_approved',
            )
            request.message_post(body=_('Solicitud aprobada y ejecutada.'), subtype_xmlid='mail.mt_note')
        return True

    def action_open_reject_wizard(self):
        self.ensure_one()
        if self.state != 'submitted':
            raise UserError(_('Solo se pueden rechazar solicitudes pendientes.'))
        if not self.env.user.has_group('bo_ws_google.group_bo_ws_google_manager'):
            raise UserError(_('Solo un administrador de Workspace puede rechazar solicitudes.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rechazar solicitud de baja'),
            'res_model': 'bo.ws.google.deactivation.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_request_id': self.id},
        }

    def _apply_reject(self, rejection_reason):
        self.ensure_one()
        if not self.env.user.has_group('bo_ws_google.group_bo_ws_google_manager'):
            raise UserError(_('Solo un administrador de Workspace puede rechazar solicitudes.'))
        if self.state != 'submitted':
            raise UserError(_('Solo se pueden rechazar solicitudes pendientes.'))
        if not rejection_reason:
            raise UserError(_('Indique el motivo del rechazo.'))
        self.write({
            'rejection_reason': rejection_reason,
            'approver_id': self.env.user.id,
            'state': 'rejected',
        })
        self._add_trace(
            'rejected',
            _('Solicitud rechazada: %s') % rejection_reason,
        )
        self._send_mail(
            'bo_ws_google_extended.mail_template_deactivation_rejected_id',
            'bo_ws_google_extended.mail_template_gmail_deactivation_rejected',
        )
        self.message_post(body=_('Solicitud rechazada.'), subtype_xmlid='mail.mt_note')
        return {'type': 'ir.actions.act_window_close'}

    def action_cancel(self):
        for request in self:
            if request.state not in ('draft', 'submitted'):
                raise UserError(_('No se puede cancelar una solicitud ya procesada.'))
            request.state = 'cancelled'
            request._add_trace('cancelled', _('Solicitud cancelada.'))
        return True

    def _execute_deactivation(self):
        self.ensure_one()
        employee = self.employee_id
        client = self._get_ws_client()

        if self.deactivation_action in ('suspend_backup', 'suspend_backup_delete'):
            backup_data = client.backup_user_data(employee)
            attachment = self.env['ir.attachment'].sudo().create({
                'name': 'gmail_backup_%s.json' % (employee.work_email or employee.id),
                'type': 'binary',
                'datas': base64.b64encode(
                    client.backup_to_json_bytes(backup_data)
                ),
                'mimetype': 'application/json',
                'res_model': self._name,
                'res_id': self.id,
            })
            self.write({
                'backup_done': True,
                'backup_attachment_id': attachment.id,
            })
            self._add_trace(
                'backup',
                _('Backup JSON generado (%s).') % attachment.name,
            )

        if self.deactivation_action == 'suspend_backup_delete':
            client.suspend_user(employee)
            employee.gmail_status = 'suspended'
            self.write({
                'account_archived': True,
                'active': False,
            })
            self._add_trace(
                'suspended',
                _('Cuenta suspendida en Google Workspace.'),
            )
            self._add_trace(
                'archived',
                _('Solicitud archivada en Odoo; no se eliminaron datos.'),
            )
        else:
            client.suspend_user(employee)
            employee.gmail_status = 'suspended'
            self._add_trace('suspended', _('Cuenta suspendida en Google Workspace.'))

    @api.constrains('employee_id', 'state')
    def _check_pending_unique(self):
        for request in self.filtered(lambda r: r.state in ('draft', 'submitted')):
            duplicate = self.search([
                ('employee_id', '=', request.employee_id.id),
                ('state', 'in', ['draft', 'submitted']),
                ('id', '!=', request.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'El empleado %s ya tiene una solicitud pendiente (%s).'
                ) % (request.employee_id.name, duplicate.name))
