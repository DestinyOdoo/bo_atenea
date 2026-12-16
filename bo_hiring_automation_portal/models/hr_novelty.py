# -*- coding: utf-8 -*-

from odoo import fields, models
from odoo.tools.misc import formatLang, format_date


class HrNovelty(models.Model):
    _inherit = 'hr.novelty'

    def _bo_hiring_portal_currency(self):
        self.ensure_one()
        return self.currency_id or self.env.ref('base.COP', raise_if_not_found=False)

    def bo_hiring_portal_money(self, amount):
        """Portal label for a wage in the novelty currency (COP by default)."""
        self.ensure_one()
        return formatLang(
            self.env,
            amount or 0.0,
            currency_obj=self._bo_hiring_portal_currency(),
        )

    def bo_hiring_portal_date(self, value):
        """Portal label for a datetime shown as a date, without the time."""
        self.ensure_one()
        if not value:
            return ''
        local = fields.Datetime.context_timestamp(self, value)
        return format_date(self.env, local.date())
