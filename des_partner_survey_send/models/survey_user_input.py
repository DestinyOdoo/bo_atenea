# -*- coding: utf-8 -*-

from odoo import models, fields


class SurveyUserInput(models.Model):
    _inherit = 'survey.user_input'

    assigned = fields.Boolean(
        string='Asignada a envío',
        default=False,
        help='True cuando esta respuesta está asignada a un contacto en Partner Survey Send.',
    )
