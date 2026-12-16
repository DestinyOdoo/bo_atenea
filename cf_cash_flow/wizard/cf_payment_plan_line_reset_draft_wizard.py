# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class CfPaymentPlanLineResetDraftWizard(models.TransientModel):
    """Confirm returning a payment line with one executed subpayment to draft."""

    _name = "cf.payment.plan.line.reset.draft.wizard"
    _description = "Confirmar volver a borrador"

    warning_text = fields.Text(
        string="Advertencia",
        readonly=True,
        required=True,
    )
    line_ids = fields.Many2many(
        comodel_name="cf.payment.plan.line",
        relation="cf_reset_draft_wizard_line_rel",
        string="Líneas",
    )

    def action_confirm(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No hay líneas para volver a borrador."))
        self.line_ids.with_context(
            cf_reset_draft_confirmed=True,
        )._cf_reset_lines_to_draft()
        return {"type": "ir.actions.act_window_close"}
