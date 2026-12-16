# -*- coding: utf-8 -*-

import json
import logging

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DIRECTORY_SCOPES = [
    'https://www.googleapis.com/auth/admin.directory.user',
    'https://www.googleapis.com/auth/admin.directory.group',
    'https://www.googleapis.com/auth/admin.directory.group.member',
]


class BoWsGoogleApiClient:
    """Google Admin SDK Directory API client (service account + domain delegation)."""

    def __init__(self, env):
        self.env = env
        params = env['ir.config_parameter'].sudo()
        self.service_account_json = (
            params.get_param('bo_ws_google.service_account_json') or ''
        ).strip()
        self.delegated_admin_email = (
            params.get_param('bo_ws_google.delegated_admin_email') or ''
        ).strip()
        self.default_domain = (
            params.get_param('bo_ws_google.default_domain') or ''
        ).strip().lower()

    def is_configured(self):
        return bool(self.service_account_json and self.delegated_admin_email)

    def _parse_service_account_info(self):
        try:
            return json.loads(self.service_account_json)
        except json.JSONDecodeError as exc:
            raise UserError(
                _('El JSON de la cuenta de servicio no es válido: %s') % exc
            ) from exc

    def _get_directory_service(self):
        if not self.is_configured():
            raise UserError(_(
                'Configure la cuenta de servicio y el correo del administrador '
                'delegado en Google Workspace → Configuración.'
            ))
        info = self._parse_service_account_info()
        credentials = service_account.Credentials.from_service_account_info(
            info,
            scopes=DIRECTORY_SCOPES,
            subject=self.delegated_admin_email,
        )
        return build(
            'admin',
            'directory_v1',
            credentials=credentials,
            cache_discovery=False,
        )

    def _log_operation(self, endpoint, http_status, detail, error=None, employee=None):
        self.env['bo.ws.google.log'].sudo().create({
            'employee_id': employee.id if employee else False,
            'action_type': endpoint,
            'http_status': http_status,
            'detail': detail,
            'error_message': error,
            'success': http_status and 200 <= http_status < 300 and not error,
        })

    @staticmethod
    def _http_status_from_error(exc):
        if isinstance(exc, HttpError):
            return exc.resp.status if exc.resp else 0
        return 0

    @staticmethod
    def _error_message(exc):
        if isinstance(exc, HttpError):
            try:
                content = exc.content.decode() if exc.content else str(exc)
            except Exception:
                content = str(exc)
            return content[:5000]
        return str(exc)[:5000]

    def test_connection(self):
        service = self._get_directory_service()
        try:
            result = service.users().list(
                customer='my_customer',
                maxResults=1,
            ).execute()
            self._log_operation(
                'test_connection',
                200,
                _('Conexión exitosa. Usuarios visibles: %(count)s') % {
                    'count': result.get('usersTotal', 0),
                },
            )
            return result
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'test_connection',
                status,
                _('Error al probar la conexión.'),
                error=message,
            )
            raise UserError(_('Error al conectar con Google: %s') % message) from exc

    def create_user(self, employee, given_name, family_name, password):
        service = self._get_directory_service()
        payload = {
            'primaryEmail': employee.work_email,
            'name': {
                'givenName': given_name,
                'familyName': family_name,
            },
            'password': password,
            'changePasswordAtNextLogin': True,
        }
        try:
            result = service.users().insert(body=payload).execute()
            self._log_operation(
                'create',
                200,
                _('Usuario %(email)s creado exitosamente.') % {
                    'email': employee.work_email,
                },
                employee=employee,
            )
            return result
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'create',
                status,
                _('Error al crear usuario %(email)s.') % {
                    'email': employee.work_email,
                },
                error=message,
                employee=employee,
            )
            raise UserError(_('Error al crear usuario en Google: %s') % message) from exc

    def suspend_user(self, employee):
        service = self._get_directory_service()
        try:
            service.users().update(
                userKey=employee.gmail_user_id,
                body={'suspended': True},
            ).execute()
            self._log_operation(
                'inactivate',
                200,
                _('Usuario %(email)s suspendido.') % {'email': employee.work_email},
                employee=employee,
            )
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'inactivate',
                status,
                _('Error al suspender %(email)s.') % {'email': employee.work_email},
                error=message,
                employee=employee,
            )
            raise UserError(_('Error al inactivar usuario en Google: %s') % message) from exc

    def reactivate_user(self, employee):
        service = self._get_directory_service()
        try:
            service.users().update(
                userKey=employee.gmail_user_id,
                body={'suspended': False},
            ).execute()
            self._log_operation(
                'reactivate',
                200,
                _('Usuario %(email)s reactivado.') % {'email': employee.work_email},
                employee=employee,
            )
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'reactivate',
                status,
                _('Error al reactivar %(email)s.') % {'email': employee.work_email},
                error=message,
                employee=employee,
            )
            raise UserError(_('Error al reactivar usuario en Google: %s') % message) from exc

    def update_password(self, employee, password, require_password_change):
        service = self._get_directory_service()
        try:
            service.users().update(
                userKey=employee.gmail_user_id,
                body={
                    'password': password,
                    'changePasswordAtNextLogin': require_password_change,
                },
            ).execute()
            self._log_operation(
                'password',
                200,
                _('Contraseña actualizada para %(email)s.') % {
                    'email': employee.work_email,
                },
                employee=employee,
            )
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'password',
                status,
                _('Error al cambiar contraseña de %(email)s.') % {
                    'email': employee.work_email,
                },
                error=message,
                employee=employee,
            )
            raise UserError(_('Error al actualizar la contraseña: %s') % message) from exc

    def add_member_to_group(self, employee, group):
        service = self._get_directory_service()
        payload = {
            'email': employee.work_email,
            'role': 'MEMBER',
        }
        try:
            service.members().insert(
                groupKey=group.email,
                body=payload,
            ).execute()
            self._log_operation(
                'groups',
                200,
                _('%(email)s agregado al grupo %(group)s.') % {
                    'email': employee.work_email,
                    'group': group.email,
                },
                employee=employee,
            )
            return True
        except HttpError as exc:
            status = exc.resp.status if exc.resp else 0
            message = self._error_message(exc)
            if status == 409:
                self._log_operation(
                    'groups',
                    status,
                    _('%(email)s ya pertenece al grupo %(group)s.') % {
                        'email': employee.work_email,
                        'group': group.email,
                    },
                    employee=employee,
                )
                return False
            self._log_operation(
                'groups',
                status,
                _('Error al agregar %(email)s al grupo %(group)s.') % {
                    'email': employee.work_email,
                    'group': group.email,
                },
                error=message,
                employee=employee,
            )
            raise UserError(
                _('Error al sincronizar grupo %(group)s: %(error)s') % {
                    'group': group.email,
                    'error': message,
                }
            ) from exc

    def sync_groups_catalog(self):
        service = self._get_directory_service()
        Group = self.env['bo.ws.google.group'].sudo()
        created = updated = total = 0
        page_token = None
        try:
            while True:
                request = service.groups().list(
                    customer='my_customer',
                    maxResults=200,
                    pageToken=page_token,
                )
                response = request.execute()
                for item in response.get('groups', []):
                    total += 1
                    email = item.get('email')
                    if not email:
                        continue
                    vals = {
                        'name': item.get('name') or email,
                        'description': item.get('description') or False,
                        'google_group_id': item.get('id'),
                    }
                    existing = Group.search([('email', '=', email)], limit=1)
                    if existing:
                        existing.write(vals)
                        updated += 1
                    else:
                        Group.create(dict(vals, email=email))
                        created += 1
                page_token = response.get('nextPageToken')
                if not page_token:
                    break
            self._log_operation(
                'sync_groups',
                200,
                _('Catálogo sincronizado: %(total)s grupos '
                  '(creados: %(created)s, actualizados: %(updated)s).') % {
                    'total': total,
                    'created': created,
                    'updated': updated,
                },
            )
            return {'total': total, 'created': created, 'updated': updated}
        except Exception as exc:
            status = self._http_status_from_error(exc)
            message = self._error_message(exc)
            self._log_operation(
                'sync_groups',
                status,
                _('Error al sincronizar catálogo de grupos.'),
                error=message,
            )
            raise UserError(_('Error al sincronizar grupos: %s') % message) from exc
