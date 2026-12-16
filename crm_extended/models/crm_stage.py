# -*- coding: utf-8 -*-
from odoo import fields, models


class CrmStage(models.Model):
    _inherit = "crm.stage"

    active = fields.Boolean(
        string="Activo",
        default=True,
        help="Desmarque para ocultar esta etapa del pipeline y de las selecciones.",
    )
