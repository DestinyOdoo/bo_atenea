# -*- coding: utf-8 -*-

from odoo import models

from .bo_ws_google_api_client import BoWsGoogleApiClient


class BoWsGoogleService(models.AbstractModel):
    _name = 'bo.ws.google.service'
    _description = 'Servicio Google Workspace Directory API'

    def _get_api_client(self):
        return BoWsGoogleApiClient(self.env)

    def _get_directory_service(self):
        return self._get_api_client()._get_directory_service()
