# -*- coding: utf-8 -*-

from odoo import api, fields, models


class CfCashFlowAiService(models.AbstractModel):
    _name = "cf.cash.flow.ai.service"
    _description = "Cash Flow AI Service"

    AGENT_WEEK_TREASURY = "cf_cash_flow.week_treasury_advisor"
    FUTURE_WEEKS_LIMIT = 8
    # Lower ai_priority = higher urgency for Gemini planning.
    PAYMENT_PRIORITY_ORDER = (
        ("license", "Licencias"),
        ("credit", "Créditos"),
        ("loan", "Préstamos"),
        ("payroll", "Nóminas"),
    )

    @api.model
    def _format_money_full(self, amount, currency=False):
        """Full money label for AI text (never abbreviate with K/M/B).

        Example: 542130000 COP → ``$542'130.000 COP``.
        """
        value = abs(float(amount or 0.0))
        rounded = int(round(value))
        grouped = f"{rounded:,}".replace(",", "'")
        if "'" in grouped:
            head, tail = grouped.rsplit("'", 1)
            grouped = "%s.%s" % (head, tail)
        symbol = "$"
        currency_name = ""
        if currency:
            symbol = currency.symbol or currency.name or "$"
            currency_name = currency.name or ""
        label = "%s%s" % (symbol, grouped)
        if currency_name:
            label = "%s %s" % (label, currency_name)
        if amount is not None and float(amount or 0.0) < 0:
            label = "-%s" % label
        return label

    @api.model
    def _line_to_dict(self, line):
        config = line.configuration_id
        expense_type = config.expense_type_id if config else False
        currency = line.currency_id or line.week_id.currency_id
        return {
            "line_id": line.id,
            "name": line.name or "",
            "partner": line.partner_id.display_name or "",
            "amount": line.amount,
            "amount_display": self._format_money_full(line.amount, currency),
            "line_type": line.line_type,
            "date": line.date.isoformat() if line.date else False,
            "date_max": line.date_max.isoformat() if line.date_max else False,
            "scheduled_payment_date": (
                line.scheduled_payment_date.isoformat()
                if line.scheduled_payment_date else False
            ),
            "state": line.state,
            "preplan": line.preplan,
            "registration_type": line.registration_type,
            "payment_rule": config.display_name if config else "",
            "expense_type": expense_type.display_name if expense_type else "",
            "expense_type_code": expense_type.code if expense_type else "",
            "ai_payment_priority": expense_type.ai_priority if expense_type else 100,
            "bank_account": line.bank_account_id.display_name if line.bank_account_id else "",
            "invoice_ref": line.move_id.name if line.move_id else "",
            "ai_suggested_action": line.ai_suggested_action or False,
        }

    @api.model
    def _bank_balance_to_dict(self, balance):
        bank = balance.bank_account_id
        currency = balance.week_id.currency_id
        return {
            "bank_account_id": bank.id,
            "bank_account": bank.display_name or "",
            "initial_balance": balance.initial_balance,
            "initial_balance_display": self._format_money_full(
                balance.initial_balance, currency,
            ),
            "previous_week_closing_balance": balance.previous_week_closing_balance,
            "initial_balance_difference": balance.initial_balance_difference,
            "weekly_collections": balance.weekly_collections,
            "line_sum_amount": balance.line_sum_amount,
            "new_balance": balance.new_balance,
            "new_balance_display": self._format_money_full(
                balance.new_balance, currency,
            ),
            "assigned_line_count": balance.line_count,
        }

    @api.model
    def _week_summary_dict(self, week, *, include_lines=False):
        payables = week.payable_line_ids.filtered(lambda l: not l.is_omitted)
        receivables = week.receivable_line_ids.filtered(lambda l: not l.is_omitted)
        pending_payables = payables.filtered(lambda l: l.state in ("draft", "pending"))
        pending_receivables = receivables.filtered(lambda l: l.state in ("draft", "pending"))
        currency = week.currency_id
        pending_payables_total = sum(pending_payables.mapped("amount"))
        pending_receivables_total = sum(pending_receivables.mapped("amount"))
        data = {
            "week_id": week.id,
            "name": week.name,
            "date_start": week.date_start.isoformat() if week.date_start else False,
            "date_end": week.date_end.isoformat() if week.date_end else False,
            "state": week.state,
            "total_to_pay": week.total_to_pay,
            "total_to_pay_display": self._format_money_full(week.total_to_pay, currency),
            "total_to_receive": week.total_to_receive,
            "total_to_receive_display": self._format_money_full(
                week.total_to_receive, currency,
            ),
            "projected_initial_balance": week.projected_initial_balance,
            "projected_initial_balance_display": self._format_money_full(
                week.projected_initial_balance, currency,
            ),
            "difference": week.difference,
            "difference_display": self._format_money_full(week.difference, currency),
            "pending_payables_count": len(pending_payables),
            "pending_payables_total": pending_payables_total,
            "pending_payables_total_display": self._format_money_full(
                pending_payables_total, currency,
            ),
            "pending_receivables_count": len(pending_receivables),
            "pending_receivables_total": pending_receivables_total,
            "pending_receivables_total_display": self._format_money_full(
                pending_receivables_total, currency,
            ),
        }
        if include_lines:
            data["payable_lines"] = [self._line_to_dict(line) for line in pending_payables]
            data["receivable_lines"] = [self._line_to_dict(line) for line in pending_receivables]
        return data

    @api.model
    def _payment_policy_dict(self, week):
        """Expose company payment-day policy for the current week."""
        company = week.plan_id.company_id
        payment_date = week._get_payment_day_date()
        weekday_number = company._cf_get_payment_weekday() if company else 4
        weekday_label = (
            company._cf_get_payment_weekday_label() if company else "Friday"
        )
        weekday_key = (company.cf_payment_weekday or "4") if company else "4"
        payment_date_iso = payment_date.isoformat() if payment_date else False
        return {
            "payment_weekday": weekday_key,
            "payment_weekday_name": weekday_label,
            "payment_weekday_number": weekday_number,
            "week_payment_date": payment_date_iso,
            # Backward-compatible alias used by earlier agent prompts.
            "week_friday_date": payment_date_iso,
            "note": (
                "Los pagos de la empresa se realizan los %s. "
                "Prioriza execute/preplan asumiendo ejecución el %s de esta semana "
                "(week_payment_date=%s)."
            ) % (weekday_label.lower(), weekday_label.lower(), payment_date_iso or ""),
            "priority_order": [
                {"rank": idx + 1, "code": code, "label": label}
                for idx, (code, label) in enumerate(self.PAYMENT_PRIORITY_ORDER)
            ],
            "priority_rule": (
                "Prioridad de egresos (mayor a menor): "
                "1) Licencias, 2) Créditos, 3) Préstamos, 4) Nóminas; "
                "luego impuestos y demás según ai_payment_priority (menor número = más prioritario)."
            ),
        }

    @api.model
    def build_week_treasury_context(self, week):
        week.ensure_one()
        plan = week.plan_id
        future_weeks = plan.week_ids.filtered(
            lambda w: w.date_start and week.date_start and w.date_start > week.date_start
        ).sorted(key=lambda w: w.date_start)[: self.FUTURE_WEEKS_LIMIT]

        payables = week.payable_line_ids.filtered(
            lambda l: not l.is_omitted and l.state in ("draft", "pending")
        )
        receivables = week.receivable_line_ids.filtered(
            lambda l: not l.is_omitted and l.state in ("draft", "pending")
        )
        total_bank_initial = sum(week.bank_balance_ids.mapped("initial_balance"))
        total_bank_available = sum(week.bank_balance_ids.mapped("new_balance"))
        currency = week.currency_id
        pending_payables_total = sum(payables.mapped("amount"))
        pending_receivables_total = sum(receivables.mapped("amount"))

        return {
            "analysis_date": fields.Date.context_today(self).isoformat(),
            "money_format_note": (
                "Usa siempre amount_display / *_display con el número completo "
                "(ej. $542'130.000 COP). Nunca abbrevies con K, M, MM, B ni millones."
            ),
            "payment_policy": self._payment_policy_dict(week),
            "plan": {
                "id": plan.id,
                "name": plan.name,
                "date_start": plan.date_start.isoformat() if plan.date_start else False,
                "date_end": plan.date_end.isoformat() if plan.date_end else False,
                "company": plan.company_id.display_name,
                "currency": week.currency_id.name,
            },
            "current_week": self._week_summary_dict(week, include_lines=True),
            "bank_balances": {
                "total_initial_balance": total_bank_initial,
                "total_initial_balance_display": self._format_money_full(
                    total_bank_initial, currency,
                ),
                "total_projected_new_balance": total_bank_available,
                "total_projected_new_balance_display": self._format_money_full(
                    total_bank_available, currency,
                ),
                "accounts": [
                    self._bank_balance_to_dict(balance)
                    for balance in week.bank_balance_ids
                ],
            },
            "liquidity_snapshot": {
                "consolidated_initial_balance": week.total_initial_balance,
                "consolidated_initial_balance_display": self._format_money_full(
                    week.total_initial_balance, currency,
                ),
                "preplan_available_balance": week.preplan_available_balance,
                "preplan_available_balance_display": self._format_money_full(
                    week.preplan_available_balance, currency,
                ),
                "preplan_payments_total": week.preplan_payments_total,
                "preplan_payments_total_display": self._format_money_full(
                    week.preplan_payments_total, currency,
                ),
                "preplan_receivables_total": week.preplan_receivables_total,
                "preplan_receivables_total_display": self._format_money_full(
                    week.preplan_receivables_total, currency,
                ),
                "total_pending_payables": pending_payables_total,
                "total_pending_payables_display": self._format_money_full(
                    pending_payables_total, currency,
                ),
                "total_pending_receivables": pending_receivables_total,
                "total_pending_receivables_display": self._format_money_full(
                    pending_receivables_total, currency,
                ),
            },
            "payable_lines": [
                self._line_to_dict(line)
                for line in payables.sorted(
                    key=lambda l: (
                        (l.configuration_id.expense_type_id.ai_priority
                         if l.configuration_id and l.configuration_id.expense_type_id
                         else 100),
                        l.date or fields.Date.today(),
                        -l.amount,
                    )
                )
            ],
            "receivable_lines": [self._line_to_dict(line) for line in receivables.sorted("date")],
            "future_weeks": [self._week_summary_dict(future_week) for future_week in future_weeks],
            "available_actions": {
                "execute": "Registrar pago/cobro (action_set_executed). En cartera = cobrar.",
                "postpone": "Posponer una semana creando copia pendiente (action_set_postponed)",
                "cancel": "Cancelar la obligación (action_set_cancelled)",
                "paid_previously": "Marcar como ya pagado previamente (action_set_paid_previously)",
                "keep_pending": "Mantener pendiente sin cambio de estado",
                "factoring": "Solo cartera: sugerir factoring / descuento de cartera (no cambia estado)",
            },
        }

    @api.model
    def review_week_treasury(self, week):
        week.ensure_one()
        context_data = self.build_week_treasury_context(week)
        return self.env["bo.ai.service"].generate_json(
            self.AGENT_WEEK_TREASURY,
            context_data=context_data,
            res_model=week._name,
            res_id=week.id,
            call_type="week_treasury_advisor",
        )
