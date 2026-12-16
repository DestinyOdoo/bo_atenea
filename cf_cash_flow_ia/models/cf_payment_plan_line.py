# -*- coding: utf-8 -*-

from odoo import api, fields, models


class CfPaymentPlanLine(models.Model):
    _inherit = "cf.payment.plan.line"

    ai_suggested_action = fields.Selection(
        selection=[
            ("execute", "Execute"),
            ("postpone", "Postpone"),
            ("cancel", "Cancel"),
            ("paid_previously", "Already paid previously"),
            ("keep_pending", "Keep pending"),
            ("factoring", "Factoring"),
        ],
        string="AI suggested action",
        copy=False,
        tracking=True,
        help="Recommended treasury action for this line. For cartera: Execute = collect; "
             "Factoring = suggest factoring when collection is uncertain or urgent liquidity is needed.",
    )
    ai_suggested_action_reason = fields.Text(
        string="AI action reason",
        copy=False,
        help="Explanation from the treasury AI advisor for this line.",
    )

    def _sync_projected_payment_date_to_invoice(self):
        """Copy the scheduled (or plan) date onto the vendor bill projected payment date."""
        Move = self.env["account.move"]
        if "projected_payment_date" not in Move._fields:
            return
        for line in self:
            if not line.move_id or line.line_type not in ("invoice", "fixed"):
                continue
            payment_date = line.scheduled_payment_date or line.date
            if not payment_date:
                continue
            if line.move_id.move_type not in ("in_invoice", "in_refund"):
                continue
            if line.move_id.projected_payment_date == payment_date:
                continue
            line.move_id.sudo().write({"projected_payment_date": payment_date})

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._sync_projected_payment_date_to_invoice()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if any(key in vals for key in ("date", "scheduled_payment_date", "move_id")):
            self._sync_projected_payment_date_to_invoice()
        return res
