# -*- coding: utf-8 -*-

from odoo import _, fields, models
from odoo.exceptions import UserError


class CfPaymentPlanLineBankReturnWizard(models.TransientModel):
    """Ask for the mandatory reason before a bank return."""

    _name = "cf.payment.plan.line.bank.return.wizard"
    _description = "Devolución de subpago por el banco"

    allocation_id = fields.Many2one(
        comodel_name="cf.payment.plan.line.bank.allocation",
        string="Subpago",
        required=True,
        readonly=True,
    )
    reason = fields.Text(
        string="Razón",
        required=True,
    )

    def action_confirm(self):
        self.ensure_one()
        reason = (self.reason or "").strip()
        if not reason:
            raise UserError(_("Indique la razón de la devolución."))
        allocation = self.allocation_id
        if not allocation or allocation.state != "ejecutado":
            raise UserError(_(
                "Solo un subpago ejecutado se puede marcar como devuelto por el banco."
            ))
        line = allocation.payment_line_id
        if line:
            line.check_access_rights("write")
            line.check_access_rule("write")
        allocation.sudo().with_context(cf_from_bank_return_wizard=True).write({
            "state": "devuelto",
            "return_reason": reason,
        })
        return {"type": "ir.actions.act_window_close"}
