# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfPaymentPlanExecuteWizard(models.TransientModel):
    """Wizard to execute payments with account allocation."""

    _name = "cf.payment.plan.execute.wizard"
    _description = "Execute Payments Wizard"

    payment_line_ids = fields.Many2many(
        comodel_name="cf.payment.plan.line",
        relation="cf_payment_plan_execute_wizard_payment_line_rel",
        string="Payment lines",
        help="Lines to execute (from context when opened from action_set_executed).",
    )
    allocation_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.execute.wizard.line",
        inverse_name="wizard_id",
        string="Allocations",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        line_ids = self.env.context.get("default_payment_line_ids", [])
        if line_ids and "allocation_line_ids" in fields_list:
            lines = self.env["cf.payment.plan.line"].browse(line_ids).filtered(
                lambda l: not l.is_omitted
                and l.state in ("draft", "pending")
                and l.line_type in ("fixed", "invoice", "receivable")
            )
            vals = []
            for line in lines:
                vals.append((0, 0, {
                    "payment_line_id": line.id,
                    "amount": line.amount,
                    "bank_account_id": line.bank_account_id.id if line.bank_account_id else False,
                }))
            res["allocation_line_ids"] = vals
        return res

    def action_confirm(self):
        self.ensure_one()
        if not self.allocation_line_ids:
            raise UserError(_("Add at least one allocation."))
        Allocation = self.env["cf.payment.plan.line.bank.allocation"]
        lines_to_execute = self.env["cf.payment.plan.line"]
        for wiz_line in self.allocation_line_ids:
            if not wiz_line.bank_account_id or wiz_line.amount <= 0:
                continue
            Allocation.create({
                "payment_line_id": wiz_line.payment_line_id.id,
                "bank_account_id": wiz_line.bank_account_id.id,
                "amount": wiz_line.amount,
            })
            if wiz_line.payment_line_id not in lines_to_execute:
                lines_to_execute |= wiz_line.payment_line_id
        vals = {"state": "executed"}
        receivables = lines_to_execute.filtered(lambda l: l.line_type == "receivable")
        if receivables:
            vals["is_collected"] = True
        lines_to_execute.with_context(cf_skip_line_week_log=True).write(vals)
        for line in lines_to_execute:
            line._cf_log_line_event(_(
                "User %(user)s executed line %(line)s."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
            })
        return {"type": "ir.actions.act_window_close"}


class CfPaymentPlanExecuteWizardLine(models.TransientModel):
    """Line of the execute wizard."""

    _name = "cf.payment.plan.execute.wizard.line"
    _description = "Execute Wizard Line"

    wizard_id = fields.Many2one(
        comodel_name="cf.payment.plan.execute.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    payment_line_id = fields.Many2one(
        comodel_name="cf.payment.plan.line",
        string="Payment line",
        required=True,
        domain="[('line_type', 'in', ('fixed', 'invoice', 'receivable')), ('state', 'in', ('draft', 'pending'))]",
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank account",
        domain="[('partner_id', '=', company_partner_id)]",
    )
    company_partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="payment_line_id.company_id.partner_id",
        string="Company partner",
    )
    amount = fields.Monetary(
        string="Amount",
        required=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="payment_line_id.currency_id",
        string="Currency",
    )
