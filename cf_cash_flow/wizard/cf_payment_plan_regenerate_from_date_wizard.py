# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CfPaymentPlanRegenerateFromDateWizard(models.TransientModel):
    """Wizard to regenerate plan lines from a given date onward."""

    _name = "cf.payment.plan.regenerate.from.date.wizard"
    _description = "Regenerate Plan From Date Wizard"

    plan_id = fields.Many2one(
        comodel_name="cf.payment.plan",
        string="Payment plan",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    date_from = fields.Date(
        string="From date",
        required=True,
        help="Only lines with date on or after this date will be cleared (draft) and regenerated.",
    )

    @api.constrains("date_from", "plan_id")
    def _check_date_from_in_range(self):
        for wiz in self:
            if not wiz.plan_id or not wiz.date_from:
                continue
            if wiz.date_from < wiz.plan_id.date_start:
                raise UserError(
                    _("From date must be on or after the plan start date (%s).")
                    % wiz.plan_id.date_start
                )
            if wiz.date_from > wiz.plan_id.date_end:
                raise UserError(
                    _("From date must be on or before the plan end date (%s).")
                    % wiz.plan_id.date_end
                )

    def action_confirm(self):
        self.ensure_one()
        if not self.plan_id:
            raise UserError(_("No plan selected."))
        self.plan_id.with_context(cf_plan_date_from=self.date_from).action_generate_plan()
        self.plan_id.message_post(
            body=_("User %(user)s regenerated the plan from %(date)s.") % {
                "user": self.env.user.display_name,
                "date": self.date_from,
            },
            message_type="notification",
        )
        return {"type": "ir.actions.act_window_close"}
