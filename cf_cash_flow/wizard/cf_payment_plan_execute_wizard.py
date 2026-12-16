# -*- coding: utf-8 -*-

import re

from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare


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
    is_planning = fields.Boolean(
        string="Planear",
    )
    pay_all = fields.Boolean(
        string="Pagar todo",
        help="Abierto desde Pagar todo: cada línea es un pago grande con su banco.",
    )
    payment_bank_ids = fields.One2many(
        comodel_name="cf.payment.plan.execute.wizard.payment",
        inverse_name="wizard_id",
        string="Pagos grandes",
    )
    bank_capital_summary = fields.Html(
        string="Capital por banco",
        compute="_compute_bank_capital_summary",
        sanitize=False,
    )

    def _register_hook(self):
        res = super()._register_hook()
        self._cf_ensure_planning_keeps_executed_rows()
        return res

    def _cf_ensure_planning_keeps_executed_rows(self):
        """Keep locked subpayments readonly and force-save their values.

        Readonly x2many cells are dropped by the web client unless force_save
        is set. Without it, Ejecutar creates wizard lines with an empty
        payment_line_id and PostgreSQL rejects the insert.
        """
        view = self.env.ref(
            "cf_cash_flow.view_cf_payment_plan_execute_wizard_form",
            raise_if_not_found=False,
        )
        if not view:
            return
        arch = view.arch or ""
        old_planning_lock = "(parent.is_planning and state == 'ejecutado')"
        if (
            'name="payment_line_id"' in arch
            and 'force_save="1"' in arch
            and "cf_frozen" in arch
            and arch.count('force_save="1"') >= 5
            and old_planning_lock not in arch
        ):
            return
        # Only subpayments that already existed as executed or returned are
        # locked. A row marked Ejecutado while planning stays editable.
        locked_readonly = 'readonly="cf_frozen"'
        stale_readonly = (
            'readonly="cf_frozen or (parent.is_planning and state == \'ejecutado\')"',
            'readonly="parent.is_planning and state == \'ejecutado\'"',
        )

        def _patch_field(match):
            tag = match.group(0)
            if "force_save=" not in tag:
                tag = tag.replace("/>", ' force_save="1"/>', 1)
            if 'name="cf_frozen"' in tag or 'name="remainder_base"' in tag:
                return tag
            if "readonly=" not in tag:
                tag = tag.replace("/>", " %s/>" % locked_readonly, 1)
            else:
                for stale in stale_readonly:
                    tag = tag.replace(stale, locked_readonly)
            return tag

        updated = re.sub(
            r'<field\b[^>]*\bname="(?:cf_frozen|schedule_date|payment_line_id|bank_account_id|amount|remainder_base|state)"[^>]*/>',
            _patch_field,
            arch,
        )
        if updated != arch:
            view.sudo().write({"arch": updated})

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        planning = bool(self.env.context.get("cf_plan_payment"))
        if "is_planning" in fields_list:
            res["is_planning"] = planning
        line_ids = self.env.context.get("default_payment_line_ids", [])
        if line_ids and "allocation_line_ids" in fields_list:
            payable_states = ("draft", "pending") if planning else (
                "draft", "pending", "planeado", "parcialmente_ejecutado",
            )
            lines = self.env["cf.payment.plan.line"].browse(line_ids).filtered(
                lambda line: not line.is_omitted
                and (
                    (
                        line.line_type == "receivable"
                        and line.state in ("draft", "pending")
                    )
                    or (
                        line.line_type in ("fixed", "invoice")
                        and line.state in payable_states
                    )
                )
            )
            vals = []
            for line in lines:
                if planning:
                    draft_allocs = line.bank_allocation_ids.filtered(
                        lambda alloc: alloc.state == "borrador"
                    )
                    if draft_allocs:
                        for alloc in draft_allocs:
                            vals.append((0, 0, {
                                "payment_line_id": line.id,
                                "amount": alloc.amount,
                                "remainder_base": alloc.amount,
                                "bank_account_id": alloc.bank_account_id.id,
                                "schedule_date": (
                                    alloc.schedule_date
                                    or line.scheduled_payment_date
                                    or line.date
                                ),
                                "state": "planificado",
                            }))
                        continue
                    kept = self._cf_planning_kept_amount(line)
                    rounding = line.currency_id.rounding or 0.01
                    remainder = line.amount - kept
                    if line.currency_id:
                        remainder = line.currency_id.round(remainder)
                    if float_compare(remainder, 0.0, precision_rounding=rounding) <= 0:
                        continue
                    vals.append((0, 0, {
                        "payment_line_id": line.id,
                        "amount": remainder,
                        "remainder_base": remainder,
                        "bank_account_id": (
                            line.bank_account_id.id if line.bank_account_id else False
                        ),
                        "schedule_date": line.scheduled_payment_date or line.date,
                        "state": "planificado",
                    }))
                    continue
                if line.bank_allocation_ids:
                    for alloc in line.bank_allocation_ids:
                        frozen = alloc.state in ("ejecutado", "devuelto")
                        vals.append((0, 0, {
                            "payment_line_id": line.id,
                            "amount": alloc.amount,
                            "remainder_base": alloc.amount,
                            "bank_account_id": alloc.bank_account_id.id,
                            "schedule_date": (
                                alloc.schedule_date
                                or line.scheduled_payment_date
                                or line.date
                            ),
                            "state": alloc.state,
                            "cf_frozen": frozen,
                        }))
                    continue
                vals.append((0, 0, {
                    "payment_line_id": line.id,
                    "amount": line.amount,
                    "remainder_base": line.amount,
                    "bank_account_id": line.bank_account_id.id if line.bank_account_id else False,
                    "schedule_date": line.scheduled_payment_date or line.date,
                    "state": "ejecutado",
                }))
            res["allocation_line_ids"] = vals
        if self.env.context.get("cf_pay_all"):
            res = self._cf_pay_all_defaults(res, fields_list)
        return res

    # ------------------------------------------------------------------
    # Capital de cada banco mientras se planea.
    # ------------------------------------------------------------------

    def _cf_capital_planned_rows(self):
        """(week, bank account, amount) of what this window is going to plan."""
        self.ensure_one()
        rows = []
        if self.pay_all:
            lines = self.payment_line_ids.filtered(
                lambda line: line.line_type in ("fixed", "invoice")
            )
            week = lines[:1].week_id
            for big in self.payment_bank_ids:
                if big.bank_account_id and week:
                    rows.append((week, big.bank_account_id, big.amount or 0.0))
            return rows
        for row in self.allocation_line_ids:
            line = row.payment_line_id
            if (
                not line
                or line.line_type not in ("fixed", "invoice")
                or row.cf_frozen
                or row.state not in ("planificado", "ejecutado")
                or not row.bank_account_id
                or not line.week_id
            ):
                continue
            rows.append((line.week_id, row.bank_account_id, row.amount or 0.0))
        return rows

    def _cf_capital_replaced_allocations(self):
        """Subpayments this window deletes and creates again (not counted twice)."""
        self.ensure_one()
        if not self.pay_all:
            return self.env["cf.payment.plan.line.bank.allocation"]
        return self.payment_line_ids.mapped("bank_allocation_ids").filtered(
            lambda alloc: alloc.state in ("borrador", "planificado")
        )

    def _cf_capital_status(self):
        """Capital, already planned and available per week and bank account."""
        self.ensure_one()
        if not self.is_planning and not self.pay_all:
            return []
        Balance = self.env["cf.payment.plan.week.bank.balance"].sudo()
        Allocation = self.env["cf.payment.plan.line.bank.allocation"].sudo()
        replaced = self._cf_capital_replaced_allocations()
        new_by_key = {}
        for week, account, amount in self._cf_capital_planned_rows():
            key = (week.id, account.id)
            new_by_key.setdefault(key, [week, account, 0.0])
            new_by_key[key][2] += amount
        status = []
        for week, account, new_amount in new_by_key.values():
            balance = Balance.search([
                ("week_id", "=", week.id),
                ("bank_account_id", "=", account.id),
            ], limit=1)
            capital = (balance.initial_balance + balance.weekly_collections) if balance else 0.0
            committed_allocs = Allocation.search([
                ("week_id", "=", week.id),
                ("bank_account_id", "=", account.id),
                ("state", "in", ("planificado", "ejecutado")),
            ]).filtered(
                lambda alloc: alloc.payment_line_id.line_type in ("fixed", "invoice")
                and alloc.id not in replaced.ids
            )
            committed = sum(committed_allocs.mapped("amount"))
            currency = week.currency_id or self.env.company.currency_id
            status.append({
                "week": week,
                "account": account,
                "capital": capital,
                "committed": committed,
                "new": new_amount,
                "available": currency.round(capital - committed - new_amount),
                "currency": currency,
                "has_balance": bool(balance),
            })
        return status

    def _cf_capital_exceeded(self):
        exceeded = []
        for item in self._cf_capital_status():
            rounding = item["currency"].rounding or 0.01
            if float_compare(item["available"], 0.0, precision_rounding=rounding) < 0:
                exceeded.append(item)
        return exceeded

    @api.model
    def _cf_capital_message(self, item):
        account = item["account"]
        currency = item.get("currency")
        fmt = (
            currency.format
            if currency
            else lambda value: f"{value:,.2f}"
        )
        return _(
            "En este banco no tienes más capital: %(bank)s. "
            "Capital de la semana %(capital)s, ya planeado %(committed)s, "
            "este planear suma %(new)s, te pasas por %(over)s."
        ) % {
            "bank": account.display_name or account.acc_number or "",
            "capital": fmt(item["capital"]),
            "committed": fmt(item["committed"]),
            "new": fmt(item["new"]),
            "over": fmt(abs(item["available"])),
        }

    def _cf_raise_if_over_capital(self):
        exceeded = self._cf_capital_exceeded()
        if exceeded:
            raise UserError("\n".join(
                self._cf_capital_message(item) for item in exceeded
            ))

    def _cf_capital_warning(self):
        """Onchange alert while planning: the bank has no more capital."""
        exceeded = self._cf_capital_exceeded()
        if not exceeded:
            return None
        return {
            "warning": {
                "title": _("Sin capital en el banco"),
                "message": "\n".join(
                    self._cf_capital_message(item) for item in exceeded
                ),
            }
        }

    @api.depends(
        "is_planning",
        "pay_all",
        "payment_line_ids",
        "allocation_line_ids.amount",
        "allocation_line_ids.bank_account_id",
        "allocation_line_ids.state",
        "allocation_line_ids.payment_line_id",
        "payment_bank_ids.amount",
        "payment_bank_ids.bank_account_id",
    )
    def _compute_bank_capital_summary(self):
        for wizard in self:
            status = wizard._cf_capital_status()
            if not status:
                wizard.bank_capital_summary = False
                continue
            rows = Markup("")
            for item in status:
                over = item["available"] < 0
                color = "text-danger fw-bold" if over else "text-success"
                rows += Markup(
                    "<tr><td>%s</td><td class='text-end'>%s</td>"
                    "<td class='text-end'>%s</td><td class='text-end'>%s</td>"
                    "<td class='text-end %s'>%s</td></tr>"
                ) % (
                    item["account"].display_name or "",
                    item["currency"].format(item["capital"]),
                    item["currency"].format(item["committed"]),
                    item["currency"].format(item["new"]),
                    color,
                    item["currency"].format(item["available"]),
                )
            wizard.bank_capital_summary = (
                Markup(
                    "<table class='table table-sm'><thead><tr>"
                    "<th>Banco</th><th class='text-end'>Capital de la semana</th>"
                    "<th class='text-end'>Ya planeado</th>"
                    "<th class='text-end'>Este planear</th>"
                    "<th class='text-end'>Disponible</th></tr></thead><tbody>"
                )
                + rows
                + Markup("</tbody></table>")
            )

    # ------------------------------------------------------------------
    # Pagar todo: one big payment split by bank, broken down per line.
    # ------------------------------------------------------------------

    @api.model
    def _cf_pay_all_remainder(self, line):
        """What is still to pay on a line: its amount minus what is executed."""
        executed = sum(line.bank_allocation_ids.filtered(
            lambda alloc: alloc.state == "ejecutado"
        ).mapped("amount"))
        remainder = (line.amount or 0.0) - executed
        if line.currency_id:
            remainder = line.currency_id.round(remainder)
        return remainder

    @api.model
    def _cf_pay_all_payables(self, lines):
        """(line, remainder) for every line with something left to pay, in order."""
        result = []
        for line in lines.sorted(lambda l: (l.scheduled_payment_date or l.date, l._origin.id or 0)):
            if line.is_omitted or line.line_type not in ("fixed", "invoice"):
                continue
            if line.state not in ("draft", "pending", "planeado", "parcialmente_ejecutado"):
                continue
            rounding = line.currency_id.rounding or 0.01
            remainder = self._cf_pay_all_remainder(line)
            if float_compare(remainder, 0.0, precision_rounding=rounding) > 0:
                result.append((line, remainder))
        return result

    @api.model
    def _cf_pay_all_split(self, payables, bigs):
        """Fill each big payment, in order, with the small payments.

        A small payment that does not fit in what is left of a big payment
        is split: one part goes with that bank and the rest with the next
        one. The parts of one small payment always add up to it.
        Returns dicts with line, amount, bank and schedule date.
        """
        queue = [[line, remainder] for line, remainder in payables]
        rows = []
        index = 0
        for big in bigs:
            left = big["amount"] or 0.0
            while index < len(queue):
                line, pending = queue[index]
                rounding = line.currency_id.rounding or 0.01
                if float_compare(left, 0.0, precision_rounding=rounding) <= 0:
                    break
                take = min(pending, left)
                if line.currency_id:
                    take = line.currency_id.round(take)
                rows.append({
                    "line": line,
                    "amount": take,
                    "bank_id": big["bank_id"],
                    "schedule_date": big["schedule_date"],
                })
                left -= take
                queue[index][1] = pending - take
                if float_compare(queue[index][1], 0.0, precision_rounding=rounding) <= 0:
                    index += 1
        for line, pending in queue[index:]:
            rounding = line.currency_id.rounding or 0.01
            if float_compare(pending, 0.0, precision_rounding=rounding) > 0:
                rows.append({
                    "line": line,
                    "amount": pending,
                    "bank_id": False,
                    "schedule_date": False,
                })
        return rows

    @api.model
    def _cf_pay_all_row_vals(self, row):
        line = row["line"]
        return {
            "payment_line_id": line._origin.id or line.id,
            "amount": row["amount"],
            "remainder_base": row["amount"],
            "bank_account_id": row["bank_id"] or False,
            "schedule_date": (
                row["schedule_date"] or line.scheduled_payment_date or line.date
            ),
            "state": "planificado",
        }

    def _cf_pay_all_bigs(self):
        return [
            {
                "amount": big.amount,
                "bank_id": big.bank_account_id.id,
                "schedule_date": big.schedule_date,
            }
            for big in self.payment_bank_ids
        ]

    @api.model
    def _cf_pay_all_defaults(self, res, fields_list):
        lines = self.env["cf.payment.plan.line"].browse(
            self.env.context.get("default_payment_line_ids", [])
        )
        payables = self._cf_pay_all_payables(lines)
        total = sum(remainder for _line, remainder in payables)
        first = payables[0][0] if payables else lines[:1]
        currency = first.currency_id if first else self.env.company.currency_id
        week = first.week_id if first else self.env["cf.payment.plan.week"]
        schedule_date = (
            (week and week._get_payment_day_date())
            or (first and (first.scheduled_payment_date or first.date))
            or False
        )
        if week and schedule_date and not (week.date_start <= schedule_date <= week.date_end):
            schedule_date = first.scheduled_payment_date or first.date
        big = {
            "amount": total,
            "remainder_base": total,
            "schedule_date": schedule_date,
            "bank_account_id": False,
            "currency_id": currency.id,
            "company_partner_id": (
                first.company_id.partner_id.id if first else self.env.company.partner_id.id
            ),
        }
        res["is_planning"] = True
        res["pay_all"] = True
        res["payment_line_ids"] = [(6, 0, [line.id for line, _rem in payables])]
        res["payment_bank_ids"] = [(0, 0, big)]
        rows = self._cf_pay_all_split(payables, [{
            "amount": total,
            "bank_id": False,
            "schedule_date": schedule_date,
        }])
        res["allocation_line_ids"] = [
            (0, 0, self._cf_pay_all_row_vals(row)) for row in rows
        ]
        return res

    @api.onchange("payment_bank_ids")
    def _onchange_payment_bank_ids(self):
        """Split the big payment and rebuild the per-line breakdown.

        When the amount of a big payment is lowered, a new big payment with
        what is missing appears below, with the same date and no bank. Any
        change of amount, bank or date is copied to the small payments.
        """
        Payment = self.env["cf.payment.plan.execute.wizard.payment"]
        for wizard in self:
            if not wizard.pay_all:
                continue
            payables = wizard._cf_pay_all_payables(wizard.payment_line_ids)
            total = sum(remainder for _line, remainder in payables)
            currency = wizard.payment_bank_ids[:1].currency_id or self.env.company.currency_id
            rounding = currency.rounding or 0.01
            dirty = wizard.payment_bank_ids.filtered(
                lambda big: float_compare(
                    big.amount or 0.0, big.remainder_base or 0.0,
                    precision_rounding=rounding,
                ) != 0
                and big.amount > 0
            )
            for big in dirty:
                big.remainder_base = big.amount
            current = sum(wizard.payment_bank_ids.mapped("amount"))
            if dirty and float_compare(current, total, precision_rounding=rounding) < 0:
                source = dirty[-1]
                missing = currency.round(total - current)
                wizard.payment_bank_ids = wizard.payment_bank_ids | Payment.new({
                    "amount": missing,
                    "remainder_base": missing,
                    "schedule_date": source.schedule_date,
                    "bank_account_id": False,
                    "currency_id": source.currency_id.id,
                    "company_partner_id": source.company_partner_id.id,
                })
            rows = wizard._cf_pay_all_split(payables, wizard._cf_pay_all_bigs())
            wizard.allocation_line_ids = [(5, 0, 0)] + [
                (0, 0, wizard._cf_pay_all_row_vals(row)) for row in rows
            ]
        return self._cf_capital_warning()

    def _cf_confirm_pay_all(self):
        """Create the planned subpayments of Pagar todo from the big payments."""
        payables = self._cf_pay_all_payables(self.payment_line_ids)
        if not payables:
            raise UserError(_("No hay pagos pendientes por pagar en esta semana."))
        total = sum(remainder for _line, remainder in payables)
        currency = payables[0][0].currency_id or self.env.company.currency_id
        rounding = currency.rounding or 0.01
        errors = []
        for index, big in enumerate(self.payment_bank_ids, start=1):
            if not big.bank_account_id:
                errors.append(_("El pago grande %s no tiene banco.") % index)
            if not big.schedule_date:
                errors.append(_("El pago grande %s no tiene fecha de programación.") % index)
            if float_compare(big.amount or 0.0, 0.0, precision_rounding=rounding) <= 0:
                errors.append(_("El pago grande %s tiene un valor vacío o en cero.") % index)
        big_total = sum(self.payment_bank_ids.mapped("amount"))
        if float_compare(big_total, total, precision_rounding=rounding) != 0:
            errors.append(_(
                "Los pagos grandes suman %(big)s y lo que falta por pagar es %(total)s. "
                "Tiene que ser el valor exacto, ni menos ni más."
            ) % {"big": big_total, "total": total})
        if errors:
            raise UserError("\n".join(errors))
        self._cf_raise_if_over_capital()
        rows = self._cf_pay_all_split(payables, self._cf_pay_all_bigs())
        lines = self.env["cf.payment.plan.line"].browse(
            [line._origin.id or line.id for line, _rem in payables]
        )
        Allocation = self.env["cf.payment.plan.line.bank.allocation"]
        stale = lines.mapped("bank_allocation_ids").filtered(
            lambda alloc: alloc.state in ("borrador", "planificado")
        )
        if stale:
            stale.sudo().with_context(cf_skip_parent_sync=True).unlink()
        for row in rows:
            Allocation.sudo().with_context(cf_skip_parent_sync=True).create(
                {
                    key: value
                    for key, value in self._cf_pay_all_row_vals(row).items()
                    if key != "remainder_base"
                }
            )
        lines.invalidate_recordset(["bank_allocation_ids"])
        for line in lines:
            states = set(line.bank_allocation_ids.mapped("state"))
            new_state = (
                "parcialmente_ejecutado" if "ejecutado" in states else "planeado"
            )
            if line.state != new_state:
                line.with_context(cf_skip_line_week_log=True).write({"state": new_state})
            line._cf_log_line_event(_(
                "El usuario %(user)s planeó %(line)s con Pagar todo."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
            })
        return {"type": "ir.actions.act_window_close"}

    @api.model
    def _cf_planning_kept_amount(self, payment_line):
        """Amounts that stay hidden while planning: ejecutado and planificado only."""
        return sum(payment_line.bank_allocation_ids.filtered(
            lambda alloc: alloc.state in ("ejecutado", "planificado")
        ).mapped("amount"))

    @api.model
    def _cf_wizard_line_counts_for_total(self, wiz_line):
        """Returned rows never enter the amount check, even if state was dropped."""
        if wiz_line.state == "devuelto":
            return False
        # Frozen returned rows can lose their state on save; only frozen
        # ejecutado must keep counting.
        if wiz_line.cf_frozen and wiz_line.state != "ejecutado":
            return False
        return True

    @api.model
    def _cf_confirm_coverage_total(self, payment_line, wiz_lines, planning):
        """Amount that must equal the payment line. Returned never counts."""
        if planning:
            wizard_total = sum(wiz_lines.mapped("amount"))
            return wizard_total + self._cf_planning_kept_amount(payment_line)
        return sum(
            wiz_line.amount or 0.0
            for wiz_line in wiz_lines
            if self._cf_wizard_line_counts_for_total(wiz_line)
        )

    @api.onchange("allocation_line_ids")
    def _onchange_allocation_line_ids(self):
        """Add the unpaid remainder when a split line amount changes.

        The new line keeps the date, the payment line and the state of the
        one that was edited. The bank stays empty so it is chosen by hand.
        Existing lines stay: assigning only the new command would drop them
        on a wizard that is not saved yet, so the next edit after a delete
        no longer shows the remainder.
        """
        WizardLine = self.env["cf.payment.plan.execute.wizard.line"]
        for wizard in self:
            if wizard.pay_all:
                continue
            if len(wizard.payment_line_ids) == 1:
                for line in wizard.allocation_line_ids.filtered(
                    lambda item: not item.payment_line_id
                ):
                    line.payment_line_id = wizard.payment_line_ids
            dirty = wizard.allocation_line_ids.filtered(
                lambda line: not line.cf_frozen
                and line.state != "devuelto"
                and wizard._cf_split_amount_changed(line)
                and line.amount > 0
            )
            for line in dirty:
                line.remainder_base = line.amount
            created = WizardLine.browse()
            for payment_line in dirty.mapped("payment_line_id"):
                rounding = payment_line.currency_id.rounding or 0.01
                siblings = wizard.allocation_line_ids.filtered(
                    lambda line: line.payment_line_id == payment_line
                    and wizard._cf_wizard_line_counts_for_total(line)
                )
                total = sum(siblings.mapped("amount"))
                if wizard.is_planning:
                    total += wizard._cf_planning_kept_amount(payment_line)
                if float_compare(total, payment_line.amount, precision_rounding=rounding) >= 0:
                    continue
                remainder = payment_line.amount - total
                if payment_line.currency_id:
                    remainder = payment_line.currency_id.round(remainder)
                if float_compare(remainder, 0.0, precision_rounding=rounding) <= 0:
                    continue
                source = dirty.filtered(
                    lambda line: line.payment_line_id == payment_line
                )[-1]
                created |= WizardLine.new({
                    "payment_line_id": payment_line.id,
                    "schedule_date": (
                        source.schedule_date
                        or payment_line.scheduled_payment_date
                        or payment_line.date
                    ),
                    "bank_account_id": False,
                    "amount": remainder,
                    "remainder_base": remainder,
                    "state": source.state or (
                        "planificado" if wizard.is_planning else "ejecutado"
                    ),
                })
            if created:
                wizard.allocation_line_ids = wizard.allocation_line_ids | created
        return self._cf_capital_warning()

    @api.model
    def _cf_split_amount_changed(self, line):
        rounding = line.currency_id.rounding or 0.01
        return bool(line.payment_line_id) and float_compare(
            line.amount or 0.0,
            line.remainder_base or 0.0,
            precision_rounding=rounding,
        ) != 0

    def action_confirm(self):
        self.ensure_one()
        if self.pay_all:
            return self._cf_confirm_pay_all()
        if not self.allocation_line_ids:
            raise UserError(_("Add at least one allocation."))
        planning = self.is_planning or bool(self.env.context.get("cf_plan_payment"))
        if len(self.payment_line_ids) == 1:
            missing_payment_line = self.allocation_line_ids.filtered(
                lambda line: not line.payment_line_id
            )
            if missing_payment_line:
                missing_payment_line.write({
                    "payment_line_id": self.payment_line_ids.id,
                })
        # Drop blank "Add a line" rows that the editable list may still send.
        empty_rows = self.allocation_line_ids.filtered(
            lambda line: not line.payment_line_id
            and not line.bank_account_id
            and not line.amount
        )
        if empty_rows:
            empty_rows.with_context(cf_allow_empty_wizard_unlink=True).unlink()
        errors = []
        grouped = {}
        for wiz_line in self.allocation_line_ids:
            line = wiz_line.payment_line_id
            if line:
                label = line.partner_id.display_name or line.name or str(line.id)
            else:
                label = _("sin línea")
            if not line:
                errors.append(_("Hay un reparto sin línea de pago."))
                continue
            grouped.setdefault(line, self.env["cf.payment.plan.execute.wizard.line"])
            grouped[line] |= wiz_line
            # Returned / broken frozen rows are visible but never validated.
            if not self._cf_wizard_line_counts_for_total(wiz_line):
                continue
            if not wiz_line.bank_account_id:
                errors.append(_("%s no tiene cuenta de origen.") % label)
            if wiz_line.amount <= 0:
                errors.append(_("%s tiene un valor vacío o en cero.") % label)
        for line, wiz_lines in grouped.items():
            rounding = line.currency_id.rounding or 0.01
            total = self._cf_confirm_coverage_total(line, wiz_lines, planning)
            if float_compare(total, line.amount, precision_rounding=rounding) != 0:
                errors.append(_(
                    "%(partner)s vale %(expected)s y el reparto suma %(total)s. "
                    "Tiene que ser el valor exacto, ni menos ni más "
                    "(sin contar subpagos devueltos)."
                ) % {
                    "partner": line.partner_id.display_name or line.name or str(line.id),
                    "expected": line.amount,
                    "total": total,
                })
        if errors:
            raise UserError("\n".join(errors))
        if planning:
            self._cf_raise_if_over_capital()
        Allocation = self.env["cf.payment.plan.line.bank.allocation"]
        lines_to_execute = self.env["cf.payment.plan.line"].concat(*grouped.keys())
        if planning:
            stale = lines_to_execute.mapped("bank_allocation_ids").filtered(
                lambda alloc: alloc.state == "borrador"
            )
        else:
            stale = lines_to_execute.mapped("bank_allocation_ids").filtered(
                lambda alloc: alloc.state in ("borrador", "planificado")
            )
        if stale:
            stale.sudo().with_context(cf_skip_parent_sync=True).unlink()
        for wiz_line in self.allocation_line_ids:
            if wiz_line.cf_frozen or wiz_line.state == "devuelto":
                continue
            # Planning keeps the state chosen on each row: a part marked
            # Ejecutado is already paid, the rest stays to be paid.
            # Executing pays every open row (borrador or planificado).
            if planning:
                alloc_state = wiz_line.state or "planificado"
            else:
                alloc_state = "ejecutado"
            Allocation.sudo().with_context(cf_skip_parent_sync=True).create({
                "payment_line_id": wiz_line.payment_line_id.id,
                "bank_account_id": wiz_line.bank_account_id.id,
                "amount": wiz_line.amount,
                "schedule_date": (
                    wiz_line.schedule_date
                    or wiz_line.payment_line_id.scheduled_payment_date
                    or wiz_line.payment_line_id.date
                ),
                "state": alloc_state,
            })
        payables = lines_to_execute.filtered(
            lambda line: line.line_type in ("fixed", "invoice")
        )
        receivables = lines_to_execute.filtered(lambda line: line.line_type == "receivable")
        if receivables:
            receivables.with_context(cf_skip_line_week_log=True).write({
                "state": "executed",
                "is_collected": True,
            })
        line_states = {}
        if payables:
            payables.invalidate_recordset(["bank_allocation_ids"])
            for line in payables:
                states = set(line.bank_allocation_ids.mapped("state"))
                has_executed = "ejecutado" in states
                # Devuelto is history, not pending work: it must not keep the
                # line in parcialmente_ejecutado when everything else is done.
                has_open = bool(states & {"planificado", "borrador"})
                if has_executed and has_open:
                    new_state = "parcialmente_ejecutado"
                elif has_executed:
                    new_state = "executed"
                elif "planificado" in states:
                    new_state = "planeado"
                elif "borrador" in states:
                    # Every subpayment was left as borrador by hand: nothing is
                    # planned, so the line stays (or goes back to) draft.
                    new_state = "draft"
                else:
                    new_state = "planeado" if planning else "executed"
                line_states[line.id] = new_state
                if line.state != new_state:
                    line.with_context(cf_skip_line_week_log=True).write({
                        "state": new_state,
                    })
        for line in lines_to_execute:
            if line_states.get(line.id) == "parcialmente_ejecutado":
                message = _(
                    "El usuario %(user)s dejó la línea %(line)s parcialmente ejecutada."
                )
            elif line_states.get(line.id) == "executed":
                message = _(
                    "El usuario %(user)s ejecutó la línea %(line)s."
                )
            elif line_states.get(line.id) == "draft":
                message = _(
                    "El usuario %(user)s dejó la línea %(line)s en borrador: "
                    "todos sus subpagos quedaron en borrador."
                )
            elif planning and line.line_type in ("fixed", "invoice"):
                message = _(
                    "El usuario %(user)s planeó la línea %(line)s."
                )
            elif line_states.get(line.id) == "planeado":
                message = _(
                    "El usuario %(user)s dejó la línea %(line)s planeada."
                )
            else:
                message = _(
                    "El usuario %(user)s ejecutó la línea %(line)s."
                )
            line._cf_log_line_event(message % {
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
    schedule_date = fields.Date(
        string="Fecha de programación",
        required=True,
        default=fields.Date.context_today,
        help="Se copia de la fecha de programación de la línea de pago y se puede cambiar.",
    )
    payment_line_id = fields.Many2one(
        comodel_name="cf.payment.plan.line",
        string="Payment line",
        required=True,
        domain="[('line_type', 'in', ('fixed', 'invoice', 'receivable')), ('state', 'in', ('draft', 'pending', 'planeado', 'parcialmente_ejecutado', 'executed'))]",
    )
    state = fields.Selection(
        selection=[
            ("borrador", "Borrador"),
            ("planificado", "Planificado"),
            ("ejecutado", "Ejecutado"),
            ("devuelto", "Devuelto"),
        ],
        string="Estado",
        default="planificado",
        required=True,
    )
    cf_frozen = fields.Boolean(
        string="Bloqueado",
        help="Subpago que ya estaba ejecutado o devuelto. No se puede modificar al ejecutar.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Fill payment_line_id when the web client drops readonly cells."""
        for vals in vals_list:
            if vals.get("payment_line_id") or not vals.get("wizard_id"):
                continue
            wizard = self.env["cf.payment.plan.execute.wizard"].browse(vals["wizard_id"])
            if len(wizard.payment_line_ids) == 1:
                vals["payment_line_id"] = wizard.payment_line_ids.id
        return super().create(vals_list)

    def unlink(self):
        if (
            not self.env.context.get("cf_allow_empty_wizard_unlink")
            and self.filtered("cf_frozen")
        ):
            raise UserError(_(
                "Un subpago ejecutado o devuelto no se puede quitar al ejecutar."
            ))
        return super().unlink()

    @api.constrains("schedule_date", "payment_line_id")
    def _check_schedule_date_in_week_range(self):
        for wiz_line in self:
            week = wiz_line.payment_line_id.week_id
            if (
                wiz_line.cf_frozen
                or wiz_line.state in ("ejecutado", "devuelto")
                or not wiz_line.schedule_date
                or not week
                or not week.date_start
                or not week.date_end
            ):
                continue
            if wiz_line.schedule_date < week.date_start or wiz_line.schedule_date > week.date_end:
                raise UserError(_(
                    "La fecha de programación (%(value)s) debe estar entre %(start)s y "
                    "%(end)s (días de la semana seleccionada)."
                ) % {
                    "value": wiz_line.schedule_date,
                    "start": week.date_start,
                    "end": week.date_end,
                })

    @api.onchange("payment_line_id")
    def _onchange_payment_line_id(self):
        if self.payment_line_id:
            self.schedule_date = (
                self.payment_line_id.scheduled_payment_date or self.payment_line_id.date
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
    remainder_base = fields.Monetary(
        string="Monto base",
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="payment_line_id.currency_id",
        string="Currency",
    )


class CfPaymentPlanExecuteWizardPayment(models.TransientModel):
    """Big payment of Pagar todo: part of the total paid from one bank."""

    _name = "cf.payment.plan.execute.wizard.payment"
    _description = "Pago grande de Pagar todo"
    _order = "id"

    wizard_id = fields.Many2one(
        comodel_name="cf.payment.plan.execute.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    schedule_date = fields.Date(
        string="Fecha de programación",
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Banco",
        domain="[('partner_id', '=', company_partner_id)]",
    )
    amount = fields.Monetary(
        string="Valor",
        currency_field="currency_id",
    )
    remainder_base = fields.Monetary(
        string="Monto base",
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Moneda",
    )
    company_partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Company partner",
    )


class CfPaymentPlanWeekPayAll(models.Model):
    _inherit = "cf.payment.plan.week"

    def action_pay_all(self):
        """Plan everything still to pay this week as one big payment."""
        self.ensure_one()
        Wizard = self.env["cf.payment.plan.execute.wizard"]
        payables = Wizard._cf_pay_all_payables(self.payable_line_ids)
        if not payables:
            raise UserError(_(
                "No hay pagos pendientes por pagar en esta semana."
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("Pagar todo"),
            "res_model": "cf.payment.plan.execute.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payment_line_ids": [line.id for line, _rem in payables],
                "cf_plan_payment": True,
                "cf_pay_all": True,
            },
        }
