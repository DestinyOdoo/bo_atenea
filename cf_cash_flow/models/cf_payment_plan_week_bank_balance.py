# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CfPaymentPlanWeekBankBalance(models.Model):
    """Bank balance per week: initial balance, sum of assigned payments, new balance."""

    _name = "cf.payment.plan.week.bank.balance"
    _description = "Cash Flow Week Bank Balance"
    _order = "week_id, bank_account_id"

    week_id = fields.Many2one(
        comodel_name="cf.payment.plan.week",
        string="Week",
        required=True,
        ondelete="cascade",
    )
    week_state = fields.Selection(
        related="week_id.state",
        string="Week state",
        store=False,
    )
    plan_id = fields.Many2one(
        comodel_name="cf.payment.plan",
        related="week_id.plan_id",
        string="Plan",
        store=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="week_id.plan_id.company_id",
        string="Company",
        store=True,
    )
    company_partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="company_id.partner_id",
        string="Company partner",
        readonly=True,
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank account",
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="week_id.currency_id",
        string="Currency",
    )
    initial_balance = fields.Monetary(
        string="Initial balance",
        currency_field="currency_id",
        default=0.0,
    )
    previous_week_closing_balance = fields.Monetary(
        string="Previous week closing balance",
        compute="_compute_previous_week_balances",
        store=True,
        currency_field="currency_id",
        help="Closing (new) balance of the same account in the previous week.",
    )
    initial_balance_difference = fields.Monetary(
        string="Difference (previous vs initial)",
        compute="_compute_previous_week_balances",
        store=True,
        currency_field="currency_id",
        help="Difference: Previous week closing balance minus current initial balance.",
    )
    line_sum_amount = fields.Monetary(
        string="Sum of assigned lines",
        compute="_compute_line_sum_amount",
        store=True,
        currency_field="currency_id",
        help="Sum of amounts from payment lines (payables) assigned to this bank account in the week.",
    )
    weekly_collections = fields.Monetary(
        string="Weekly collections",
        compute="_compute_weekly_collections",
        store=True,
        currency_field="currency_id",
        help="Sum of receivable amounts collected and allocated to this bank account in the week.",
    )
    new_balance = fields.Monetary(
        string="New balance",
        compute="_compute_new_balance",
        store=True,
        currency_field="currency_id",
        help="Initial balance plus weekly collections minus sum of assigned payments.",
    )
    line_count = fields.Integer(
        string="Lines",
        compute="_compute_line_count",
    )
    receivable_line_count = fields.Integer(
        string="Receivables",
        compute="_compute_receivable_line_count",
    )

    @api.depends(
        "week_id",
        "bank_account_id",
        "week_id.payable_line_ids.bank_account_id",
        "week_id.payable_line_ids.bank_allocation_ids.bank_account_id",
    )
    def _compute_line_count(self):
        for rec in self:
            if not rec.week_id or not rec.bank_account_id:
                rec.line_count = 0
                continue
            direct = rec.week_id.payable_line_ids.filtered(
                lambda l: l.bank_account_id == rec.bank_account_id
            )
            via_alloc = rec.week_id.payable_line_ids.filtered(
                lambda l: rec.bank_account_id in l.bank_allocation_ids.bank_account_id
            )
            rec.line_count = len(direct | via_alloc)

    @api.depends(
        "week_id",
        "bank_account_id",
        "week_id.receivable_line_ids.bank_allocation_ids.bank_account_id",
    )
    def _compute_receivable_line_count(self):
        for rec in self:
            if not rec.week_id or not rec.bank_account_id:
                rec.receivable_line_count = 0
                continue
            recs = rec.week_id.receivable_line_ids.filtered(
                lambda l: rec.bank_account_id in l.bank_allocation_ids.bank_account_id
            )
            rec.receivable_line_count = len(recs)

    @api.depends(
        "week_id",
        "bank_account_id",
        "week_id.payable_line_ids.amount",
        "week_id.payable_line_ids.bank_account_id",
        "week_id.payable_line_ids.bank_allocation_ids.bank_account_id",
        "week_id.payable_line_ids.bank_allocation_ids.amount",
    )
    def _compute_line_sum_amount(self):
        for rec in self:
            if not rec.week_id or not rec.bank_account_id:
                rec.line_sum_amount = 0.0
                continue
            # Sum from payables with bank_account_id set
            lines_direct = rec.week_id.payable_line_ids.filtered(
                lambda l: l.bank_account_id == rec.bank_account_id
            )
            direct_sum = sum(lines_direct.mapped("amount"))
            # Sum from allocations for payables (fixed, invoice) only
            allocations = self.env["cf.payment.plan.line.bank.allocation"].search([
                ("week_id", "=", rec.week_id.id),
                ("bank_account_id", "=", rec.bank_account_id.id),
            ])
            payables_alloc = allocations.filtered(
                lambda a: a.payment_line_id.line_type in ("fixed", "invoice")
            )
            allocation_sum = sum(payables_alloc.mapped("amount"))
            rec.line_sum_amount = direct_sum + allocation_sum

    @api.depends(
        "week_id",
        "bank_account_id",
        "week_id.receivable_line_ids.bank_allocation_ids.bank_account_id",
        "week_id.receivable_line_ids.bank_allocation_ids.amount",
    )
    def _compute_weekly_collections(self):
        for rec in self:
            if not rec.week_id or not rec.bank_account_id:
                rec.weekly_collections = 0.0
                continue
            allocations = self.env["cf.payment.plan.line.bank.allocation"].search([
                ("week_id", "=", rec.week_id.id),
                ("bank_account_id", "=", rec.bank_account_id.id),
            ])
            rec_alloc = allocations.filtered(
                lambda a: a.payment_line_id.line_type == "receivable"
            )
            rec.weekly_collections = sum(rec_alloc.mapped("amount"))

    @api.depends("initial_balance", "line_sum_amount", "weekly_collections")
    def _compute_new_balance(self):
        for rec in self:
            rec.new_balance = (
                rec.initial_balance + rec.weekly_collections - rec.line_sum_amount
            )

    @api.depends(
        "week_id.date_start",
        "week_id.plan_id.week_ids.bank_balance_ids.initial_balance",
        "week_id.plan_id.week_ids.bank_balance_ids.line_sum_amount",
        "week_id.plan_id.week_ids.bank_balance_ids.weekly_collections",
        "bank_account_id",
        "initial_balance",
    )
    def _compute_previous_week_balances(self):
        for rec in self:
            prev_closing = 0.0
            if rec.week_id and rec.week_id.date_start and rec.bank_account_id:
                plan = rec.week_id.plan_id
                prev_week_end = rec.week_id.date_start - timedelta(days=1)
                prev_week = plan.week_ids.filtered(
                    lambda w: w.date_end == prev_week_end
                )[:1]
                if prev_week:
                    prev_balance = self.search([
                        ("week_id", "=", prev_week.id),
                        ("bank_account_id", "=", rec.bank_account_id.id),
                    ], limit=1)
                    if prev_balance:
                        prev_closing = prev_balance.new_balance
            rec.previous_week_closing_balance = prev_closing
            rec.initial_balance_difference = prev_closing - rec.initial_balance

    def action_open_assigned_lines(self):
        """Open payment lines (payables) assigned to this bank account in the week."""
        self.ensure_one()
        line_ids = (
            self.week_id.payable_line_ids.filtered(
                lambda l: l.bank_account_id == self.bank_account_id
            ).ids
            + self.week_id.payable_line_ids.filtered(
                lambda l: self.bank_account_id in l.bank_allocation_ids.bank_account_id
            ).ids
        )
        line_ids = list(set(line_ids))
        return {
            "type": "ir.actions.act_window",
            "name": _("Payment lines – %s") % (self.bank_account_id.acc_number or _("Bank account")),
            "res_model": "cf.payment.plan.line",
            "view_mode": "tree,form",
            "domain": [("id", "in", line_ids)],
            "context": {
                "default_plan_id": self.plan_id.id,
                "default_week_id": self.week_id.id,
                "default_bank_account_id": self.bank_account_id.id,
                "default_line_type": "fixed",
            },
        }

    def _raise_if_week_complete(self):
        for rec in self:
            if rec.week_id and rec.week_id.state == "complete":
                raise UserError(
                    _(
                        "Cannot modify bank balance lines for week %(week)s: the week is complete."
                    )
                    % {"week": rec.week_id.display_name}
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            wid = vals.get("week_id")
            if wid:
                week = self.env["cf.payment.plan.week"].browse(wid)
                if week.exists() and week.state == "complete":
                    raise UserError(
                        _(
                            "Cannot create bank balance lines for week %(week)s: the week is complete."
                        )
                        % {"week": week.display_name}
                    )
        return super().create(vals_list)

    def write(self, vals):
        self._raise_if_week_complete()
        return super().write(vals)

    def unlink(self):
        self._raise_if_week_complete()
        return super().unlink()

    def action_open_receivable_lines(self):
        """Open receivable lines (cartera) collected into this bank account in the week."""
        self.ensure_one()
        line_ids = self.week_id.receivable_line_ids.filtered(
            lambda l: self.bank_account_id in l.bank_allocation_ids.bank_account_id
        ).ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Receivable lines – %s") % (self.bank_account_id.acc_number or _("Bank account")),
            "res_model": "cf.payment.plan.line",
            "view_mode": "tree,form",
            "domain": [("id", "in", line_ids)],
            "context": {
                "default_plan_id": self.plan_id.id,
                "default_week_id": self.week_id.id,
                "default_line_type": "receivable",
            },
        }
