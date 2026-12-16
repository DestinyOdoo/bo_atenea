# -*- coding: utf-8 -*-

from odoo import fields, models


class CalendarEvent(models.Model):
    _inherit = 'calendar.event'

    bo_hiring_interview = fields.Boolean(
        string='Hiring Interview',
        copy=False,
        index=True,
    )
