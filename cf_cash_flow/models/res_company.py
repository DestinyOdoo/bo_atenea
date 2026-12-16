# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import fields, models


CF_PAYMENT_WEEKDAY_SELECTION = [
    ("0", "Monday"),
    ("1", "Tuesday"),
    ("2", "Wednesday"),
    ("3", "Thursday"),
    ("4", "Friday"),
    ("5", "Saturday"),
    ("6", "Sunday"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    cf_payment_weekday = fields.Selection(
        selection=CF_PAYMENT_WEEKDAY_SELECTION,
        string="Payment day",
        default="4",
        help="Weekday when the company executes treasury payments. "
             "Used to suggest the scheduled payment date on weekly planning lines.",
    )

    def _cf_get_payment_weekday(self):
        """Return payment weekday as int (Monday=0 … Sunday=6). Default Friday."""
        self.ensure_one()
        try:
            return int(self.cf_payment_weekday if self.cf_payment_weekday is not None else 4)
        except (TypeError, ValueError):
            return 4

    def _cf_get_payment_weekday_label(self):
        """Localized label of the configured payment weekday."""
        self.ensure_one()
        selection = dict(self._fields["cf_payment_weekday"]._description_selection(self.env))
        key = self.cf_payment_weekday or "4"
        return selection.get(key) or selection.get("4") or "Friday"

    def _cf_get_payment_date_for_week_start(self, week_start):
        """Payment date inside the week that starts on ``week_start`` (Monday)."""
        self.ensure_one()
        if not week_start:
            return False
        return week_start + timedelta(days=self._cf_get_payment_weekday())
