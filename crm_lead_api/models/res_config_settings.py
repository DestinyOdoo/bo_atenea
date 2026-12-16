# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Mantiene el bloque en Ajustes CRM solo como acceso/ayuda.
    # La configuración real vive en crm.lead.api.process.
    crm_lead_api_info = fields.Boolean(
        string="CRM Lead API",
        default=True,
    )
