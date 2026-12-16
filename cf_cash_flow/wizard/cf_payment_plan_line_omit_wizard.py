# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class CfPaymentPlanLineOmitWizard(models.TransientModel):
    """Wizard to omit payment/cartera lines with a required reason."""

    _name = "cf.payment.plan.line.omit.wizard"
    _description = "Omit Payment Plan Lines Wizard"

    line_ids = fields.Many2many(
        comodel_name="cf.payment.plan.line",
        relation="cf_payment_plan_line_omit_wizard_rel",
        string="Lines",
        required=True,
    )
    reason = fields.Text(
        string="Omission reason",
        required=True,
        help="Explain why these lines should leave cartera/payments.",
    )

    def action_confirm(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: not l.is_omitted)
        if not lines:
            raise UserError(_("There are no active lines to omit."))
        if not (self.reason or "").strip():
            raise UserError(_("Please enter an omission reason."))
        lines.with_context(
            cf_omit_reason=self.reason.strip(),
            cf_omit_source="user",
        ).unlink()
        return {"type": "ir.actions.act_window_close"}
