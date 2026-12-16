# -*- coding: utf-8 -*-

import json
import logging

from googleapiclient.errors import HttpError

from odoo import _
from odoo.exceptions import UserError

from odoo.addons.bo_ws_google.models.bo_ws_google_api_client import BoWsGoogleApiClient

_logger = logging.getLogger(__name__)


class BoWsGoogleApiClientExtended(BoWsGoogleApiClient):

    def get_user(self, employee):
        service = self._get_directory_service()
        try:
            return service.users().get(userKey=employee.gmail_user_id).execute()
        except Exception as exc:
            message = self._error_message(exc)
            raise UserError(_('Error al obtener usuario de Google: %s') % message) from exc

    def list_user_groups(self, employee):
        service = self._get_directory_service()
        groups = []
        page_token = None
        try:
            while True:
                response = service.groups().list(
                    userKey=employee.work_email,
                    maxResults=200,
                    pageToken=page_token,
                ).execute()
                groups.extend(response.get('groups', []))
                page_token = response.get('nextPageToken')
                if not page_token:
                    break
            return groups
        except HttpError as exc:
            if exc.resp and exc.resp.status == 404:
                return []
            message = self._error_message(exc)
            raise UserError(_('Error al listar grupos del usuario: %s') % message) from exc

    def backup_user_data(self, employee):
        user_data = self.get_user(employee)
        groups = self.list_user_groups(employee)
        payload = {
            'user': user_data,
            'groups': groups,
            'work_email': employee.work_email,
            'gmail_user_id': employee.gmail_user_id,
        }
        self._log_operation(
            'backup',
            200,
            _('Backup de datos generado para %(email)s.') % {
                'email': employee.work_email,
            },
            employee=employee,
        )
        return payload

    def delete_user(self, employee):
        """Suspende la cuenta en Google (no elimina datos en Odoo)."""
        return self.suspend_user(employee)

    @staticmethod
    def backup_to_json_bytes(backup_data):
        return json.dumps(backup_data, indent=2, ensure_ascii=False, default=str).encode('utf-8')
