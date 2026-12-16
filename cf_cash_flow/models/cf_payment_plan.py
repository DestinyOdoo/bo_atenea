# -*- coding: utf-8 -*-
import logging
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CfPaymentPlan(models.Model):
    """Projected payment plan for a date range."""

    _name = "cf.payment.plan"
    _description = "Cash Flow Payment Plan"
    _order = "date_start desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    date_start = fields.Date(
        string="Start date",
        required=True,
    )
    date_end = fields.Date(
        string="End date",
        required=True,
    )
    configuration_ids = fields.Many2many(
        comodel_name="cf.payment.configuration",
        relation="cf_payment_plan_configuration_rel",
        column1="plan_id",
        column2="configuration_id",
        string="Payment configurations",
        help="If left empty, all active configurations for the company within the range will be used.",
    )
    week_ids = fields.One2many(
        comodel_name="cf.payment.plan.week",
        inverse_name="plan_id",
        string="Weeks",
        help="Weeks (Monday–Sunday) into which the plan is split.",
    )
    line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="plan_id",
        string="Payment lines",
    )
    payable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="plan_id",
        domain=[("line_type", "in", ("fixed", "invoice"))],
        string="Payable lines",
        help="Projections and vendor bills.",
    )
    receivable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="plan_id",
        domain=[("line_type", "=", "receivable")],
        string="Receivable lines",
        help="Customer invoices (receivables).",
    )
    total_amount = fields.Monetary(
        string="Total planned",
        compute="_compute_total_amount",
        store=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    state = fields.Selection(
        selection=[
            ("draft", _("Draft")),
            ("confirmed", _("Confirmed")),
            ("done", _("Done")),
            ("cancelled", _("Cancelled")),
        ],
        string="State",
        default="draft",
        required=True,
        tracking=True,
    )
    can_regenerate_plan = fields.Boolean(
        string="Can regenerate",
        compute="_compute_can_regenerate_plan",
        help="True if all lines are in draft (regenerate is allowed).",
    )
    bank_balance_ids = fields.One2many(
        comodel_name="cf.payment.plan.week.bank.balance",
        compute="_compute_bank_balance_ids",
        string="Bank balances",
    )

    @api.depends("week_ids", "week_ids.bank_balance_ids")
    def _compute_bank_balance_ids(self):
        for plan in self:
            plan.bank_balance_ids = self.env["cf.payment.plan.week.bank.balance"].search(
                [("week_id", "in", plan.week_ids.ids)]
            )

    @api.depends("line_ids.state")
    def _compute_can_regenerate_plan(self):
        for plan in self:
            plan.can_regenerate_plan = all(
                line.state == "draft" for line in plan.line_ids
            )

    @api.depends("line_ids.amount")
    def _compute_total_amount(self):
        for plan in self:
            plan.total_amount = sum(plan.line_ids.mapped("amount"))

    @api.constrains("date_start", "date_end", "company_id")
    def _check_no_overlapping_dates(self):
        for plan in self:
            if not plan.company_id or not plan.date_start or not plan.date_end:
                continue
            overlapping = self.search([
                ("id", "!=", plan.id),
                ("company_id", "=", plan.company_id.id),
                ("date_start", "<=", plan.date_end),
                ("date_end", ">=", plan.date_start),
            ], limit=1)
            if overlapping:
                raise UserError(
                    _("Another plan already exists for this date range (company: %s). "
                      "Plans cannot overlap. Conflicting plan: %s (%s - %s).")
                    % (plan.company_id.name, overlapping.name, overlapping.date_start, overlapping.date_end)
                )

    @api.model
    def create(self, vals):
        if vals.get("name", _("New")) == _("New"):
            seq = self.env["ir.sequence"].next_by_code("cf.payment.plan") or _("New")
            vals["name"] = seq
        record = super().create(vals)
        _logger.info(
            "Creado plan de pagos CF '%s' (ID %s, compañía %s, rango %s - %s)",
            record.name,
            record.id,
            record.company_id.id,
            record.date_start,
            record.date_end,
        )
        return record

    def _get_generation_date_range(self):
        """Return (date_start, date_end) for generation. Uses context key cf_plan_date_from if set."""
        self.ensure_one()
        from_date = self.env.context.get("cf_plan_date_from")
        if from_date:
            return (from_date, self.date_end)
        return (self.date_start, self.date_end)

    def action_generate_plan(self):
        """Genera las líneas del plan de pagos y las agrupa por semana (lunes–domingo).
        Solo se borran líneas en borrador automáticas; manual y no borrador se respetan.
        Con contexto cf_plan_date_from solo se afectan líneas desde esa fecha.
        Las líneas creadas aquí llevan registration_type=automatic (cf_payment_plan_auto_line).
        Las semanas en estado «complete» no se modifican; las líneas nuevas con fecha
        en una semana cerrada se crean en la siguiente semana abierta del plan."""
        for plan in self.with_context(cf_payment_plan_auto_line=True):
            date_start, date_end = plan._get_generation_date_range()
            _logger.info(
                "Generando plan CF %s (%s - %s) para compañía %s",
                plan.name,
                date_start,
                date_end,
                plan.company_id.id,
            )
            plan._check_dates()
            plan._clear_existing_lines(from_date=date_start if self.env.context.get("cf_plan_date_from") else None)
            configurations = plan._get_configurations_for_plan()
            plan._generate_lines_from_configurations(configurations)
            plan._generate_lines_from_salary_percentages(configurations)
            plan._generate_lines_from_accounts(configurations)
            plan._generate_lines_from_vendor_bills(configurations)
            plan._generate_lines_from_receivables()
            plan._assign_lines_to_weeks()
            plan._fill_bank_balances_for_weeks()
            self.env.flush_all()  # Ensure new_balance computed before propagation
            plan._propagate_initial_balances_from_previous_week()

    def action_regenerate_from_date(self):
        """Open wizard to regenerate plan lines from a given date onward."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Regenerate from date"),
            "res_model": "cf.payment.plan.regenerate.from.date.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_plan_id": self.id,
            },
        }

    def _propagate_initial_balances_from_previous_week(self):
        """Updates initial_balance of each week's bank balances from the previous week's closing (new_balance).
        Ensures saldo inicial = saldo inicial semana anterior (previous week closing) when running the plan."""
        self.ensure_one()
        BankBalance = self.env["cf.payment.plan.week.bank.balance"]
        weeks_sorted = self.week_ids.sorted(key=lambda w: w.date_start)
        for week in weeks_sorted:
            if week.state == "complete":
                continue
            prev_week_end = week.date_start - timedelta(days=1)
            prev_week = self.week_ids.filtered(lambda w: w.date_end == prev_week_end)[:1]
            if not prev_week:
                continue
            for bal in week.bank_balance_ids:
                prev_bal = BankBalance.search([
                    ("week_id", "=", prev_week.id),
                    ("bank_account_id", "=", bal.bank_account_id.id),
                ], limit=1)
                if prev_bal:
                    bal.initial_balance = prev_bal.new_balance

    def _fill_bank_balances_for_weeks(self):
        """Creates bank balance records for each company bank account per week.
        Initial balance is taken from the previous week's closing (new_balance) when available."""
        self.ensure_one()
        company = self.company_id
        if not company.partner_id or not company.partner_id.bank_ids:
            _logger.info("Plan CF %s: compañía sin cuentas bancarias configuradas.", self.name)
            return
        BankBalance = self.env["cf.payment.plan.week.bank.balance"]
        created = 0
        for week in self.week_ids.sorted(key=lambda w: w.date_start):
            if week.state == "complete":
                continue
            prev_week_end = week.date_start - timedelta(days=1)
            prev_week = self.week_ids.filtered(lambda w: w.date_end == prev_week_end)[:1]
            for bank in company.partner_id.bank_ids:
                existing = week.bank_balance_ids.filtered(
                    lambda b: b.bank_account_id == bank
                )
                if existing:
                    continue
                initial = 0.0
                if prev_week:
                    prev_bal = BankBalance.search([
                        ("week_id", "=", prev_week.id),
                        ("bank_account_id", "=", bank.id),
                    ], limit=1)
                    if prev_bal:
                        initial = prev_bal.new_balance
                BankBalance.create({
                    "week_id": week.id,
                    "bank_account_id": bank.id,
                    "initial_balance": initial,
                })
                created += 1
        _logger.info(
            "Plan CF %s: creados %s registros de saldo en bancos.",
            self.name,
            created,
        )

    def _check_dates(self):
        self.ensure_one()
        if self.date_start > self.date_end:
            raise UserError(_("Start date cannot be after end date."))

    def _cf_generation_blocking_lines(self):
        """Líneas que impiden regenerar el mismo hueco: no borrador o registro manual (aunque borrador)."""
        self.ensure_one()
        return self.line_ids.filtered(
            lambda l: l.state != "draft" or l.registration_type == "manual"
        )

    def _clear_existing_lines(self, from_date=None):
        """Solo elimina líneas en borrador y automáticas; manual y no borrador se mantienen.
        También elimina líneas receivable incorrectas (ej. vinculadas a facturas proveedor).
        Si from_date está definido, solo se eliminan líneas con date >= from_date.
        No toca líneas de semanas en estado complete."""
        self.ensure_one()
        invalid_receivables = self.line_ids.filtered(
            lambda l: l.line_type == "receivable"
            and l.move_id
            and l.move_id.move_type in ("in_invoice", "in_refund")
            and not self._line_touches_complete_week(l)
        )
        if invalid_receivables:
            _logger.info(
                "Eliminando %s líneas receivable incorrectas (facturas proveedor) del plan CF %s",
                len(invalid_receivables),
                self.name,
            )
            invalid_receivables.unlink()
        def _draft_automatic_not_complete(line):
            if self._line_touches_complete_week(line):
                return False
            if line.state != "draft" or line.registration_type != "automatic":
                return False
            return True

        if from_date:
            draft_payables = self.line_ids.filtered(
                lambda l: _draft_automatic_not_complete(l)
                and l.line_type in ("fixed", "invoice")
                and l.date >= from_date
            )
            draft_receivables = self.line_ids.filtered(
                lambda l: _draft_automatic_not_complete(l)
                and l.line_type == "receivable"
                and l.date >= from_date
            )
            to_remove = draft_payables | draft_receivables
        else:
            to_remove = self.line_ids.filtered(
                lambda l: _draft_automatic_not_complete(l)
                and l.line_type in ("fixed", "invoice")
            )
        if to_remove:
            _logger.info(
                "Eliminando %s líneas en borrador del plan CF %s (desde %s)",
                len(to_remove),
                self.name,
                from_date or "inicio",
            )
            to_remove.unlink()
        if not from_date:
            empty_weeks = self.week_ids.filtered(
                lambda w: not w.line_ids and w.state != "complete"
            )
            if empty_weeks:
                empty_weeks.unlink()

    def _week_monday(self, d):
        """Return Monday (date) of the week containing d."""
        return d - timedelta(days=d.weekday())

    def _complete_week_mondays(self):
        """Lunes (date_start) de semanas del plan en estado complete."""
        self.ensure_one()
        return set(
            self.week_ids.filtered(lambda w: w.state == "complete").mapped("date_start")
        )

    def _is_date_in_complete_week(self, d):
        self.ensure_one()
        if not d:
            return False
        return self._week_monday(d) in self._complete_week_mondays()

    def _get_next_open_week_monday(self, d):
        """Lunes de la primera semana no cerrada en o después de la semana de d."""
        self.ensure_one()
        if not d:
            return None
        complete_mondays = self._complete_week_mondays()
        monday = self._week_monday(d)
        plan_last_monday = self._week_monday(self.date_end)
        while monday in complete_mondays:
            monday += timedelta(days=7)
            if monday > plan_last_monday:
                _logger.warning(
                    "Plan CF %s: no hay semana abierta después de %s (fuera del plan); línea omitida.",
                    self.name,
                    d,
                )
                return None
        return monday

    def _resolve_line_date_for_generation(self, payment_date):
        """Si la fecha cae en semana cerrada, usa el lunes de la siguiente semana abierta."""
        self.ensure_one()
        if not payment_date:
            return payment_date
        if not self._is_date_in_complete_week(payment_date):
            return payment_date
        return self._get_next_open_week_monday(payment_date)

    def _line_touches_complete_week(self, line):
        """True si la línea pertenece a una semana complete o su fecha cae en una."""
        self.ensure_one()
        if line.week_id and line.week_id.state == "complete":
            return True
        return bool(line.date and self._is_date_in_complete_week(line.date))

    def _create_plan_line(self, vals):
        """Crea línea; si la fecha cae en semana cerrada, la mueve a la siguiente abierta."""
        self.ensure_one()
        vals = dict(vals)
        effective_date = self._resolve_line_date_for_generation(vals.get("date"))
        if not effective_date:
            return self.env["cf.payment.plan.line"]
        if effective_date != vals.get("date"):
            vals["date"] = effective_date
        return self.env["cf.payment.plan.line"].create(vals)

    def _assign_lines_to_weeks(self):
        """Create week records (Monday–Sunday) and assign each line to its week. Reuse existing weeks.
        No modifica líneas ya asignadas a semanas complete; el resto usa la siguiente semana abierta
        si su fecha cae en una semana cerrada."""
        self.ensure_one()
        if not self.line_ids:
            return
        Week = self.env["cf.payment.plan.week"]
        weeks_by_monday = {w.date_start: w for w in self.week_ids}
        for line in self.line_ids:
            if line.week_id and line.week_id.state == "complete":
                continue
            if not line.date:
                continue
            monday = self._get_next_open_week_monday(line.date)
            if not monday:
                continue
            if line.state == "draft" and self._is_date_in_complete_week(line.date):
                line.date = monday
            sunday = monday + timedelta(days=6)
            if monday not in weeks_by_monday:
                week = Week.create({
                    "plan_id": self.id,
                    "date_start": monday,
                    "date_end": sunday,
                })
                weeks_by_monday[monday] = week
            if line.state == "draft":
                line.week_id = weeks_by_monday[monday]
        _logger.info(
            "Plan CF %s: asignadas líneas a %s semanas.",
            self.name,
            len(weeks_by_monday),
        )

    def _get_configurations_for_plan(self):
        """Obtiene las configuraciones que aplican al plan."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()

        if self.configuration_ids:
            configs = self.configuration_ids
        else:
            configs = self.env["cf.payment.configuration"].search([
                ("company_id", "=", self.company_id.id),
                ("active", "=", True),
            ])

        valid_configs = configs.filtered(
            lambda c: c._is_valid_for_range(date_start, date_end)
        )
        _logger.info(
            "Plan CF %s usará %s configuraciones (de %s encontradas)",
            self.name,
            len(valid_configs),
            len(configs),
        )
        return valid_configs

    def _compute_payroll_advanced_amount(self, config):
        """
        Compute monthly average amount from payroll for the 3 months before the plan.
        Sum of payslip line totals matching rules_includes_ids, minus lines matching
        rules_excludes_ids, divided by 3.
        """
        self.ensure_one()
        config.ensure_one()
        if not config.payroll_advanced or not config.rules_includes_ids:
            return 0.0

        date_start = self.date_start
        # Window: 3 months before plan start (payslips whose date_to is in that range)
        period_end_max = date_start - relativedelta(days=1)
        period_start_min = date_start - relativedelta(months=3)

        Payslip = self.env["hr.payslip"]
        domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "in", ("done", "paid")),
            ("date_to", ">=", period_start_min),
            ("date_to", "<=", period_end_max),
        ]
        payslips = Payslip.search(domain)
        if not payslips:
            _logger.info(
                "Plan CF %s: config '%s' payroll_advanced, no payslips in 3 months before.",
                self.name,
                config.name,
            )
            return 0.0

        include_rule_ids = config.rules_includes_ids.ids
        exclude_rule_ids = (config.rules_excludes_ids or self.env["hr.salary.rule"]).ids

        lines = self.env["hr.payslip.line"].search([
            ("slip_id", "in", payslips.ids),
            "|",
            ("salary_rule_id", "in", include_rule_ids),
            ("salary_rule_id", "in", exclude_rule_ids),
        ])
        include_total = sum(
            line.total for line in lines if line.salary_rule_id.id in include_rule_ids
        )
        exclude_total = sum(
            line.total for line in lines if line.salary_rule_id.id in exclude_rule_ids
        )
        raw_total = include_total - exclude_total
        monthly_avg = raw_total / 3.0 if raw_total else 0.0
        _logger.info(
            "Plan CF %s: config '%s' payroll_advanced -> include=%.2f exclude=%.2f -> avg=%.2f",
            self.name,
            config.name,
            include_total,
            exclude_total,
            monthly_avg,
        )
        return monthly_avg

    def _get_accounts_period_for_payment_date(self, config, payment_date):
        """
        Return (period_start, period_end) for summing account move lines credit
        when use_accounts is True. Returns (None, None) if this payment_date
        does not apply (e.g. bimonthly only has specific months).
        """
        self.ensure_one()
        config.ensure_one()
        y, m = payment_date.year, payment_date.month
        recur = config.recurrence_type

        if recur == "monthly":
            # Previous month
            period_end = payment_date - relativedelta(months=1)
            period_start = period_end.replace(day=1)
            period_end = period_start + relativedelta(months=1) - timedelta(days=1)
            return (period_start, period_end)

        if recur == "bimonthly":
            # March→Jan+Feb, May→Mar+Apr, Jul→May+Jun, Sep→Jul+Aug, Nov→Sep+Oct, Jan→Nov+Dec
            bimonthly = {1: (11, 12, -1), 3: (1, 2, 0), 5: (3, 4, 0), 7: (5, 6, 0), 9: (7, 8, 0), 11: (9, 10, 0)}
            if m not in bimonthly:
                return (None, None)
            m1, m2, year_adj = bimonthly[m]
            py = y + year_adj
            period_start = date(py, m1, 1)
            period_end = date(py, m2, 1) + relativedelta(months=1) - timedelta(days=1)
            return (period_start, period_end)

        if recur == "quarterly":
            # Jan→Oct-Dec(prev), Apr→Jan-Mar, Jul→Apr-Jun, Oct→Jul-Sep (alineado con _iter_projected_dates)
            quarterly = {1: (10, 12, -1), 4: (1, 3, 0), 7: (4, 6, 0), 10: (7, 9, 0)}
            if m not in quarterly:
                return (None, None)
            m1, m2, year_adj = quarterly[m]
            py = y + year_adj
            period_start = date(py, m1, 1)
            period_end = date(py, m2, 1) + relativedelta(months=1) - timedelta(days=1)
            return (period_start, period_end)

        if recur == "quatrimestral":
            # May→Jan-Apr, Sep→May-Aug, Jan→Sep-Dec(prev year)
            quatrimestral = {
                5: (1, 4, 0),   # May: Jan, Feb, Mar, Apr
                9: (5, 8, 0),   # Sep: May, Jun, Jul, Aug
                1: (9, 12, -1),  # Jan: Sep, Oct, Nov, Dec (prev year)
            }
            if m not in quatrimestral:
                return (None, None)
            m1, m2, year_adj = quatrimestral[m]
            py = y + year_adj
            period_start = date(py, m1, 1)
            period_end = date(py, m2, 1) + relativedelta(months=1) - timedelta(days=1)
            return (period_start, period_end)

        if recur == "semiannual":
            # July→Jan-Jun, January→Jul-Dec(prev year)
            if m == 7:
                period_start = date(y, 1, 1)
                period_end = date(y, 6, 30)
                return (period_start, period_end)
            if m == 1:
                period_start = date(y - 1, 7, 1)
                period_end = date(y - 1, 12, 31)
                return (period_start, period_end)
            return (None, None)

        if recur == "annual":
            # Full previous year; payment date uses config.month and config.day_of_month
            period_start = date(y - 1, 1, 1)
            period_end = date(y - 1, 12, 31)
            return (period_start, period_end)

        return (None, None)

    def _sum_aml_credit_for_accounts(self, account_ids, config, period_start, period_end):
        """Suma el crédito de apuntes publicados en el periodo (mismo criterio que la proyección por cuentas)."""
        self.ensure_one()
        config.ensure_one()
        if not account_ids or not period_start or not period_end:
            return 0.0
        Aml = self.env["account.move.line"]
        domain = [
            ("company_id", "=", self.company_id.id),
            ("account_id", "in", account_ids.ids),
            ("date", ">=", period_start),
            ("date", "<=", period_end),
            ("parent_state", "=", "posted"),
        ]
        if config.partner_id:
            domain.append(("partner_id", "=", config.partner_id.id))
        lines = Aml.search(domain)
        return sum(lines.mapped("credit"))

    def _compute_credit_sum_from_accounts(self, config, period_start, period_end):
        """Suma créditos de account_ids (cuentas base de la regla)."""
        self.ensure_one()
        config.ensure_one()
        return self._sum_aml_credit_for_accounts(
            config.account_ids, config, period_start, period_end
        )

    def _compute_accounts_projection_amount(self, config, period_start, period_end):
        """Importe proyectado por cuentas: suma(account_ids) menos suma(account_deduction_ids), como reglas excluidas en nómina."""
        self.ensure_one()
        config.ensure_one()
        if not period_start or not period_end:
            return 0.0
        base = self._sum_aml_credit_for_accounts(
            config.account_ids, config, period_start, period_end
        )
        deduct = self._sum_aml_credit_for_accounts(
            config.account_deduction_ids, config, period_start, period_end
        )
        return base - deduct

    def _generate_lines_from_accounts(self, configurations):
        """Generate lines from configurations with use_accounts + account_ids (sum of credit by period).
        When project_last_calculation is set, uses the amount from the first period for all."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()
        configs_accounts = configurations.filtered(
            lambda c: c.use_accounts and c.account_ids
        )
        if not configs_accounts:
            _logger.info(
                "Plan CF %s: no configurations with 'use_accounts' and accounts.",
                self.name,
            )
            return
        PlanLine = self.env["cf.payment.plan.line"]
        blocking_lines = self._cf_generation_blocking_lines()
        created = 0

        for config in configs_accounts:
            if config.recurrence_type == "annual" and not config.month:
                _logger.warning(
                    "Plan CF %s: config '%s' is annual with use_accounts but has no month set; skipping.",
                    self.name,
                    config.name,
                )
                continue
            if config.recurrence_type == "annual":
                payment_dates = []
                month_num = int(config.month)
                for year in range(date_start.year, date_end.year + 1):
                    payment_date = config._compute_day_in_month(year, month_num)
                    if date_start <= payment_date <= date_end:
                        payment_dates.append(payment_date)
            else:
                payment_dates = list(config._iter_projected_dates(date_start, date_end))
            if not payment_dates:
                continue

            if config.project_last_calculation:
                first_date = payment_dates[0]
                period_start, period_end = self._get_accounts_period_for_payment_date(
                    config, first_date
                )
                fixed_amount = 0.0
                if period_start is not None:
                    fixed_amount = self._compute_accounts_projection_amount(
                        config, period_start, period_end
                    )
                for payment_date in payment_dates:
                    existing = blocking_lines.filtered(
                        lambda l: l.configuration_id == config and l.date == payment_date
                    )
                    if existing or not fixed_amount:
                        continue
                    vals = {
                        "plan_id": self.id,
                        "date": payment_date,
                        "configuration_id": config.id,
                        "partner_id": config.partner_id.id or False,
                        "company_id": self.company_id.id,
                        "currency_id": config.currency_id.id,
                        "amount": fixed_amount,
                        "line_type": "fixed",
                        "name": config.name,
                    }
                    if self._create_plan_line(vals):
                        created += 1
            else:
                for payment_date in payment_dates:
                    existing = blocking_lines.filtered(
                        lambda l: l.configuration_id == config and l.date == payment_date
                    )
                    if existing:
                        continue
                    period_start, period_end = self._get_accounts_period_for_payment_date(
                        config, payment_date
                    )
                    if period_start is None:
                        continue
                    amount = self._compute_accounts_projection_amount(
                        config, period_start, period_end
                    )
                    if not amount:
                        continue
                    vals = {
                        "plan_id": self.id,
                        "date": payment_date,
                        "configuration_id": config.id,
                        "partner_id": config.partner_id.id or False,
                        "company_id": self.company_id.id,
                        "currency_id": config.currency_id.id,
                        "amount": amount,
                        "line_type": "fixed",
                        "name": config.name,
                    }
                    if self._create_plan_line(vals):
                        created += 1

        _logger.info(
            "Plan CF %s: created %s lines from account moves (use_accounts).",
            self.name,
            created,
        )

    def _generate_lines_from_salary_percentages(self, configurations):
        """Generate lines from configurations with use_salary_percentages and rules.
        For each payment date (month + day_of_month), sums contract[base_field] * percentage
        over active contracts and creates one line per rule.
        When project_last_calculation is set, uses the amount from the first period for all."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()
        configs_salary_pct = configurations.filtered(
            lambda c: c.use_salary_percentages and c.salary_percentage_rule_ids
        )
        if not configs_salary_pct:
            _logger.info(
                "Plan CF %s: no configurations with 'use_salary_percentages' and rules.",
                self.name,
            )
            return
        PlanLine = self.env["cf.payment.plan.line"]
        Contract = self.env["hr.contract"]
        blocking_lines = self._cf_generation_blocking_lines()
        created = 0

        for config in configs_salary_pct:
            payment_dates = list(config._iter_projected_dates(date_start, date_end))
            if not payment_dates:
                continue

            for rule in config.salary_percentage_rule_ids:
                line_name = "%s - %s (%.2f%%)" % (
                    config.name,
                    rule.name,
                    rule.percentage,
                )
                base_field = rule.base_field
                amount_by_date = {}

                if config.project_last_calculation:
                    first_date = payment_dates[0]
                    contracts = Contract.search([
                        ("state", "=", "open"),
                        ("date_start", "<=", first_date),
                        "|",
                        ("date_end", "=", False),
                        ("date_end", ">=", first_date),
                    ])
                    if Contract._fields.get("company_id"):
                        contracts = contracts.filtered(
                            lambda c: c.company_id == self.company_id
                        )
                    else:
                        contracts = contracts.filtered(
                            lambda c: c.employee_id.company_id == self.company_id
                        )
                    total_base = sum(
                        getattr(c, base_field, 0.0) or 0.0 for c in contracts
                    )
                    extra_sum = sum(
                        rule.extra_amount
                        for c in contracts
                        if rule._contract_meets_salary_condition(
                            getattr(c, base_field, 0.0) or 0.0
                        )
                    )
                    fixed_amount = (
                        total_base * (rule.percentage / 100.0) + extra_sum
                    )
                    amount_by_date = {d: fixed_amount for d in payment_dates}
                else:
                    for payment_date in payment_dates:
                        contracts = Contract.search([
                            ("state", "=", "open"),
                            ("date_start", "<=", payment_date),
                            "|",
                            ("date_end", "=", False),
                            ("date_end", ">=", payment_date),
                        ])
                        if Contract._fields.get("company_id"):
                            contracts = contracts.filtered(
                                lambda c: c.company_id == self.company_id
                            )
                        else:
                            contracts = contracts.filtered(
                                lambda c: c.employee_id.company_id == self.company_id
                            )
                        total_base = sum(
                            getattr(c, base_field, 0.0) or 0.0 for c in contracts
                        )
                        extra_sum = sum(
                            rule.extra_amount
                            for c in contracts
                            if rule._contract_meets_salary_condition(
                                getattr(c, base_field, 0.0) or 0.0
                            )
                        )
                        amount_by_date[payment_date] = (
                            total_base * (rule.percentage / 100.0) + extra_sum
                        )

                for payment_date in payment_dates:
                    amount = amount_by_date.get(payment_date, 0.0)
                    if not amount:
                        continue
                    existing = blocking_lines.filtered(
                        lambda l, cn=config, pd=payment_date, ln=line_name: (
                            l.configuration_id == cn
                            and l.date == pd
                            and l.name == ln
                        )
                    )
                    if existing:
                        continue
                    vals = {
                        "plan_id": self.id,
                        "date": payment_date,
                        "configuration_id": config.id,
                        "partner_id": config.partner_id.id or False,
                        "company_id": self.company_id.id,
                        "currency_id": config.currency_id.id,
                        "amount": amount,
                        "line_type": "fixed",
                        "name": line_name,
                    }
                    if self._create_plan_line(vals):
                        created += 1

        _logger.info(
            "Plan CF %s: created %s lines from salary percentage rules.",
            self.name,
            created,
        )

    def _generate_lines_from_configurations(self, configurations):
        """Generate lines from configurations. Skip only (config, date) pairs that already have a non-draft line."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()
        PlanLine = self.env["cf.payment.plan.line"]
        created = 0
        blocking_lines = self._cf_generation_blocking_lines()

        for config in configurations:
            # Configs with use_accounts are handled by _generate_lines_from_accounts
            if config.use_accounts and config.account_ids:
                continue
            # Configs with use_salary_percentages are handled by _generate_lines_from_salary_percentages
            if config.use_salary_percentages and config.salary_percentage_rule_ids:
                continue
            # Amount: from payroll average (3 months) if payroll_advanced, else fixed
            if config.payroll_advanced and config.rules_includes_ids:
                amount = self._compute_payroll_advanced_amount(config)
                if not amount:
                    continue
            else:
                if not config.amount:
                    continue
                amount = config.amount

            for payment_date in config._iter_projected_dates(date_start, date_end):
                existing = blocking_lines.filtered(
                    lambda l: l.configuration_id == config and l.date == payment_date
                )
                if existing:
                    continue
                vals = {
                    "plan_id": self.id,
                    "date": payment_date,
                    "configuration_id": config.id,
                    "partner_id": config.partner_id.id or False,
                    "company_id": self.company_id.id,
                    "currency_id": config.currency_id.id,
                    "amount": amount,
                    "line_type": "fixed",
                    "name": config.name,
                }
                if self._create_plan_line(vals):
                    created += 1

        _logger.info(
            "Plan CF %s: created %s lines from configurations.",
            self.name,
            created,
        )

    def _generate_lines_from_vendor_bills(self, configurations):
        """Generate lines from vendor bills for configurations with use_vendor_bills."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()
        company = self.company_id

        configs_vendor = configurations.filtered("use_vendor_bills")
        if not configs_vendor:
            _logger.info(
                "Plan CF %s: no configurations with 'use_vendor_bills' enabled.",
                self.name,
            )
            return

        Move = self.env["account.move"]
        PlanLine = self.env["cf.payment.plan.line"]
        total_created = 0

        for config in configs_vendor:
            domain = [
                ("company_id", "=", company.id),
                ("move_type", "=", "in_invoice"),
                ("state", "=", "posted"),
                ("payment_state", "not in", ("paid", "reversed")),
                ("invoice_date_due", ">=", date_start),
                ("invoice_date_due", "<=", date_end),
            ]
            if config.partner_id:
                domain.append(("partner_id", "=", config.partner_id.id))

            bills = Move.search(domain)
            _logger.info(
                "Plan CF %s: config '%s' -> %s vendor bills found.",
                self.name,
                config.name,
                len(bills),
            )

            for bill in bills:
                # No volver a procesar si ya hay línea bloqueante (no borrador, manual o misma factura)
                existing = self.line_ids.filtered(
                    lambda l: l.configuration_id == config
                    and l.move_id == bill
                    and (l.state != "draft" or l.registration_type == "manual")
                )
                if existing:
                    continue
                amount = bill.amount_residual or bill.amount_total
                vals = {
                    "plan_id": self.id,
                    "date": bill.invoice_date_due,
                    "configuration_id": config.id,
                    "partner_id": bill.partner_id.id,
                    "company_id": company.id,
                    "currency_id": bill.currency_id.id,
                    "amount": amount,
                    "line_type": "invoice",
                    "move_id": bill.id,
                    "name": "%s - %s" % (config.name, bill.name or bill.ref or ""),
                }
                if self._create_plan_line(vals):
                    total_created += 1

        _logger.info(
            "Plan CF %s: created %s lines from vendor bills.",
            self.name,
            total_created,
        )

    def _generate_lines_from_receivables(self):
        """Generate lines from customer invoices (accounts receivable) by due date."""
        self.ensure_one()
        date_start, date_end = self._get_generation_date_range()
        company = self.company_id

        Move = self.env["account.move"]
        PlanLine = self.env["cf.payment.plan.line"]

        domain = [
            ("company_id", "=", company.id),
            ("move_type", "=", "out_invoice"),
            ("journal_id.type", "=", "sale"),
            ("state", "=", "posted"),
            ("payment_state", "not in", ("paid", "reversed")),
            ("invoice_date_due", "!=", False),
            ("invoice_date_due", ">=", date_start),
            ("invoice_date_due", "<=", date_end),
        ]

        invoices = Move.search(domain)
        created = 0

        for inv in invoices:
            existing = self.line_ids.filtered(
                lambda l: l.line_type == "receivable" and l.move_id == inv
            )
            if existing:
                continue
            amount = inv.amount_residual or inv.amount_total
            if inv.move_type == "out_refund":
                amount = -amount
            vals = {
                "plan_id": self.id,
                "date": inv.invoice_date_due,
                "configuration_id": False,
                "partner_id": inv.partner_id.id,
                "company_id": company.id,
                "currency_id": inv.currency_id.id,
                "amount": amount,
                "line_type": "receivable",
                "move_id": inv.id,
                "name": _("Cartera: %s") % (inv.name or inv.ref or ""),
            }
            if self._create_plan_line(vals):
                created += 1

        _logger.info(
            "Plan CF %s: created %s lines from receivables (customer invoices).",
            self.name,
            created,
        )

    def action_confirm(self):
        for plan in self:
            if plan.state != "draft":
                continue
            plan.state = "confirmed"
            _logger.info("Plan CF %s cambiado a estado 'confirmed'.", plan.name)

    def action_set_done(self):
        for plan in self:
            if plan.state not in ("draft", "confirmed"):
                continue
            plan.state = "done"
            _logger.info("Plan CF %s cambiado a estado 'done'.", plan.name)

    def action_cancel(self):
        for plan in self:
            plan.state = "cancelled"
            _logger.info("Plan CF %s cambiado a estado 'cancelled'.", plan.name)

    def action_reset_to_draft(self):
        """Devuelve el plan a borrador (confirmed / done / cancelled). Usa write() para respetar tracking y reglas del ORM."""
        for plan in self:
            if plan.state not in ("confirmed", "done", "cancelled"):
                continue
            plan.write({"state": "draft"})
            _logger.info("Plan CF %s devuelto a estado 'draft'.", plan.name)


class CfPaymentPlanWeek(models.Model):
    """Week (Monday–Sunday) within a payment plan; lines are grouped by week."""

    _name = "cf.payment.plan.week"
    _description = "Cash Flow Payment Plan Week"
    _order = "date_start, id"

    plan_id = fields.Many2one(
        comodel_name="cf.payment.plan",
        string="Payment plan",
        required=True,
        ondelete="cascade",
    )
    date_start = fields.Date(
        string="Week start (Monday)",
        required=True,
    )
    date_end = fields.Date(
        string="Week end (Sunday)",
        required=True,
    )
    name = fields.Char(
        string="Week",
        compute="_compute_name",
        store=True,
    )
    line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="week_id",
        string="Lines",
    )
    payable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="week_id",
        domain=[("line_type", "in", ("fixed", "invoice"))],
        string="Payable lines",
        help="Projections and vendor bills.",
    )
    receivable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="week_id",
        domain=[("line_type", "=", "receivable")],
        string="Receivable lines",
        help="Customer invoices (receivables).",
    )
    bank_balance_ids = fields.One2many(
        comodel_name="cf.payment.plan.week.bank.balance",
        inverse_name="week_id",
        string="Bank balances",
    )
    line_count = fields.Integer(
        string="Lines",
        compute="_compute_line_count",
        store=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="plan_id.currency_id",
        string="Currency",
    )
    total_to_pay = fields.Monetary(
        string="Total to pay",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of payables (fixed, vendor bill) for this week.",
    )
    total_to_receive = fields.Monetary(
        string="Total to receive",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of receivables (customer invoices) for this week.",
    )
    amount_paid = fields.Monetary(
        string="Amount paid",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of payables marked as executed.",
    )
    amount_collected = fields.Monetary(
        string="Amount collected",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of receivables marked as collected.",
    )
    total_initial_balance = fields.Monetary(
        string="Consolidated initial balance",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of initial balances of all bank accounts for the week.",
    )
    projected_initial_balance_manual = fields.Boolean(
        string="Manual projected balance",
        default=False,
        copy=False,
        help="If set, the projected initial balance can be edited manually and will be used in calculations, propagating to future weeks.",
    )
    projected_initial_balance = fields.Monetary(
        string="Projected initial balance",
        compute="_compute_week_totals",
        store=True,
        readonly=False,
        currency_field="currency_id",
        help="Value from the previous week's 'Difference', or manual value when 'Manual projected balance' is checked.",
    )
    difference = fields.Monetary(
        string="Difference",
        compute="_compute_week_totals",
        store=True,
        recursive=True,
        currency_field="currency_id",
        help="Total to receive minus total to pay, plus consolidated initial balance.",
    )
    executed_difference = fields.Monetary(
        string="Executed difference",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Consolidated initial balance plus collected minus paid.",
    )
    preplan_receivables_total = fields.Monetary(
        string="Pre-planned receivables total",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of receivable (cartera) line amounts marked for pre-planning.",
    )
    preplan_payments_total = fields.Monetary(
        string="Pre-planned payments total",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Sum of payable line amounts marked for pre-planning.",
    )
    preplan_available_balance = fields.Monetary(
        string="Pre-plan available balance",
        compute="_compute_week_totals",
        store=True,
        currency_field="currency_id",
        help="Consolidated initial balance plus pre-planned receivables minus pre-planned payments.",
    )
    state = fields.Selection(
        selection=[
            ("draft", _("Draft")),
            ("in_progress", _("In Progress")),
            ("complete", _("Complete")),
        ],
        string="State",
        default="draft",
        required=True,
        copy=False,
        help="Draft/In Progress: editable. Complete: all payables and receivables must be executed, postponed or cancelled (no draft or pending).",
    )

    def action_set_complete(self):
        """Set week to complete. Validates that all payables and receivables are neither draft nor pending."""
        for week in self:
            draft_payables = week.payable_line_ids.filtered(lambda l: l.state == "draft")
            draft_receivables = week.receivable_line_ids.filtered(lambda l: l.state == "draft")
            pending_payables = week.payable_line_ids.filtered(lambda l: l.state == "pending")
            pending_receivables = week.receivable_line_ids.filtered(lambda l: l.state == "pending")
            if draft_payables:
                raise UserError(
                    _("Cannot complete week: all payment lines must not be in draft. "
                      "There are %s payable line(s) in draft.") % len(draft_payables)
                )
            if draft_receivables:
                raise UserError(
                    _("Cannot complete week: all receivable lines must not be in draft. "
                      "There are %s receivable line(s) in draft.") % len(draft_receivables)
                )
            if pending_payables:
                raise UserError(
                    _("Cannot complete week: all payment lines must not be pending. "
                      "There are %s payable line(s) in pending.") % len(pending_payables)
                )
            if pending_receivables:
                raise UserError(
                    _("Cannot complete week: all receivable lines must not be pending. "
                      "There are %s receivable line(s) in pending.") % len(pending_receivables)
                )
            week.state = "complete"

    def action_reset_week_to_draft(self):
        """Allow reverting week to draft only with special permission."""
        for week in self:
            if not self.env.user.has_group("cf_cash_flow.group_cf_cash_flow_week_revert"):
                raise UserError(
                    _("You do not have permission to revert weeks to draft.")
                )
            week.state = "draft"

    def write(self, vals):
        """Prevent edits when week is complete (except state change from action_reset or plan regenerate).
        Mark projected_initial_balance as manual when user edits it.
        Validate no draft/pending lines when changing state to complete.
        """
        if "projected_initial_balance" in vals and "projected_initial_balance_manual" not in vals:
            vals = dict(vals, projected_initial_balance_manual=True)
        for week in self:
            # Al cambiar a completado: validar que no haya líneas en borrador o pendiente
            if vals.get("state") == "complete" and week.state != "complete":
                draft_payables = week.payable_line_ids.filtered(lambda l: l.state == "draft")
                draft_receivables = week.receivable_line_ids.filtered(lambda l: l.state == "draft")
                pending_payables = week.payable_line_ids.filtered(lambda l: l.state == "pending")
                pending_receivables = week.receivable_line_ids.filtered(lambda l: l.state == "pending")
                if draft_payables:
                    raise UserError(
                        _("Cannot complete week: all payment lines must not be in draft. "
                          "There are %s payable line(s) in draft.") % len(draft_payables)
                    )
                if draft_receivables:
                    raise UserError(
                        _("Cannot complete week: all receivable lines must not be in draft. "
                          "There are %s receivable line(s) in draft.") % len(draft_receivables)
                    )
                if pending_payables:
                    raise UserError(
                        _("Cannot complete week: all payment lines must not be pending. "
                          "There are %s payable line(s) in pending.") % len(pending_payables)
                    )
                if pending_receivables:
                    raise UserError(
                        _("Cannot complete week: all receivable lines must not be pending. "
                          "There are %s receivable line(s) in pending.") % len(pending_receivables)
                    )
            if week.state == "complete":
                if set(vals.keys()) == {"state"} and vals.get("state") == "draft":
                    # Allowed: action_reset_week_to_draft (with permission)
                    pass
                elif set(vals.keys()) == {"state"} and vals.get("state") == "in_progress" and self.env.context.get("from_plan_regenerate"):
                    # Allowed: plan regeneration added new lines to this week
                    pass
                elif (
                    set(vals.keys()) == {"state"}
                    and vals.get("state") == "in_progress"
                    and self.env.context.get("cf_from_line_revert_to_draft")
                ):
                    # Allowed: cf_from_line_revert_to_draft (solo desde action_reset_line_to_draft + sudo)
                    pass
                else:
                    raise UserError(
                        _("Cannot modify a week in complete state. Use 'Reset to draft' if you have permission.")
                    )
        return super().write(vals)

    @api.depends("date_start", "date_end")
    def _compute_name(self):
        for week in self:
            if week.date_start and week.date_end:
                week.name = _("Week %s – %s") % (
                    week.date_start.strftime("%d/%m/%Y"),
                    week.date_end.strftime("%d/%m/%Y"),
                )
            else:
                week.name = ""

    @api.depends("line_ids")
    def _compute_line_count(self):
        for week in self:
            week.line_count = len(week.line_ids)

    @api.depends(
        "line_ids.amount",
        "line_ids.state",
        "line_ids.line_type",
        "line_ids.is_collected",
        "line_ids.bank_account_id",
        "line_ids.bank_allocation_ids.bank_account_id",
        "line_ids.bank_allocation_ids.bank_account_id.is_credit_card",
        "line_ids.bank_allocation_ids.amount",
        "bank_balance_ids.initial_balance",
        "date_start",
        "projected_initial_balance_manual",
        "plan_id.week_ids.difference",
        "plan_id.week_ids.date_start",
        "plan_id.week_ids.date_end",
        "line_ids.preplan",
    )
    def _compute_week_totals(self):
        for week in self.sorted(key=lambda w: w.date_start or date.min):
            payables = week.line_ids.filtered(
                lambda l: l.line_type in ("fixed", "invoice")
            )
            receivables = week.line_ids.filtered(
                lambda l: l.line_type == "receivable"
            )
            week.total_to_pay = sum(payables.mapped("amount"))
            week.total_to_receive = sum(receivables.mapped("amount"))
            # amount_paid: exclude amounts paid via credit card (only non-credit-card counts)
            amount_paid_total = 0.0
            for line in payables.filtered(lambda l: l.state == "executed"):
                if line.bank_allocation_ids:
                    amount_paid_total += sum(
                        a.amount
                        for a in line.bank_allocation_ids
                        if not (a.bank_account_id and a.bank_account_id.is_credit_card)
                    )
                elif line.bank_account_id and not line.bank_account_id.is_credit_card:
                    amount_paid_total += line.amount
                elif not line.bank_account_id:
                    amount_paid_total += 0.0
                else:
                    amount_paid_total += 0.0  # credit card direct
            week.amount_paid = amount_paid_total
            week.amount_collected = sum(
                receivables.filtered("is_collected").mapped("amount")
            )
            week.total_initial_balance = sum(
                week.bank_balance_ids.mapped("initial_balance")
            )
            prev_week_end = (week.date_start - timedelta(days=1)) if week.date_start else None
            prev_week = (
                week.plan_id.week_ids.filtered(
                    lambda w: w.date_end == prev_week_end
                )[:1]
                if week.plan_id and prev_week_end
                else self.env["cf.payment.plan.week"]
            )
            if not week.projected_initial_balance_manual:
                week.projected_initial_balance = prev_week.difference if prev_week else 0.0
            week.difference = (
                week.total_to_receive - week.total_to_pay + week.projected_initial_balance
            )
            week.executed_difference = (
                week.total_initial_balance + week.amount_collected - week.amount_paid
            )
            preplanned_receivables = receivables.filtered(lambda l: l.preplan)
            week.preplan_receivables_total = sum(preplanned_receivables.mapped("amount"))
            preplanned_payables = payables.filtered(lambda l: l.preplan)
            week.preplan_payments_total = sum(preplanned_payables.mapped("amount"))
            week.preplan_available_balance = (
                week.total_initial_balance
                + week.preplan_receivables_total
                - week.preplan_payments_total
            )

    def action_open_week_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Lines – %s") % (self.name or _("Week")),
            "res_model": "cf.payment.plan.line",
            "view_mode": "tree,form",
            "domain": [("week_id", "=", self.id)],
            "context": {"default_plan_id": self.plan_id.id, "default_week_id": self.id},
        }


class CfPaymentPlanLine(models.Model):
    """Projected payment detail per plan."""

    _name = "cf.payment.plan.line"
    _description = "Cash Flow Payment Plan Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date, id"

    name = fields.Char(
        string="Description",
        tracking=True,
    )
    plan_id = fields.Many2one(
        comodel_name="cf.payment.plan",
        string="Payment plan",
        required=True,
        ondelete="cascade",
    )
    week_id = fields.Many2one(
        comodel_name="cf.payment.plan.week",
        string="Week",
        ondelete="set null",
        index=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", _("Draft")),
            ("pending", _("Pending")),
            ("executed", _("Executed")),
            ("postponed", _("Postponed")),
            ("cancelled", _("Cancelled")),
        ],
        string="State",
        default="draft",
        required=True,
        tracking=True,
    )
    date = fields.Date(
        string="Payment date",
        required=True,
        tracking=True,
    )
    date_max = fields.Date(
        string="Maximum date",
        tracking=True,
        help="Optional latest date for this payment (payables only).",
    )
    configuration_id = fields.Many2one(
        comodel_name="cf.payment.configuration",
        string="Payment rule",
        required=False,
        ondelete="restrict",
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner / Beneficiary",
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    company_partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="company_id.partner_id",
        string="Company partner",
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    amount = fields.Monetary(
        string="Amount",
        required=True,
        tracking=True,
    )
    line_type = fields.Selection(
        selection=[
            ("fixed", "Fixed projection"),
            ("invoice", "Vendor bill"),
            ("receivable", "Customer invoice"),
        ],
        string="Line type",
        required=True,
    )
    registration_type = fields.Selection(
        selection=[
            ("automatic", _("Automatically")),
            ("manual", _("Manually")),
        ],
        string="Record type",
        required=True,
        default="automatic",
        tracking=True,
        help="Automatically: created by plan generation. Manually: created from the cash flow screens.",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Invoice",
        help="Related vendor bill or customer invoice (if applicable).",
        tracking=True,
    )
    is_collected = fields.Boolean(
        string="Collected",
        default=False,
        tracking=True,
        help="Mark as collected when the customer has paid (for receivable lines).",
    )
    preplan = fields.Boolean(
        string="Pre-plan",
        default=False,
        tracking=True,
        copy=False,
        help="If set, this line is included in weekly pre-planning (payables: outflows; receivables: cartera inflows).",
    )
    bank_account_id = fields.Many2one(
        comodel_name="res.partner.bank",
        string="Bank account",
        help="Bank account from which this payment will be made.",
        tracking=True,
    )
    bank_allocation_ids = fields.One2many(
        comodel_name="cf.payment.plan.line.bank.allocation",
        inverse_name="payment_line_id",
        string="Bank allocations",
        help="Breakdown of amounts paid via each bank account (from execute wizard).",
    )
    bank_allocation_count = fields.Integer(
        string="Allocation count",
        compute="_compute_bank_allocation_count",
    )

    @api.depends("bank_allocation_ids")
    def _compute_bank_allocation_count(self):
        for rec in self:
            rec.bank_allocation_count = len(rec.bank_allocation_ids)

    def action_view_allocations(self):
        """Open form view to show bank account breakdown."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bank breakdown – %s") % (self.name or _("Line")),
            "res_model": "cf.payment.plan.line",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("plan_id") and vals.get("week_id"):
                week = self.env["cf.payment.plan.week"].browse(vals["week_id"])
                if week.exists() and week.plan_id:
                    vals["plan_id"] = week.plan_id.id
            elif not vals.get("plan_id") and self.env.context.get("default_week_id"):
                week = self.env["cf.payment.plan.week"].browse(
                    self.env.context["default_week_id"]
                )
                if week.exists() and week.plan_id:
                    vals["plan_id"] = week.plan_id.id
            # line_type automático según pestaña (context default_line_type)
            if not vals.get("line_type") and self.env.context.get("default_line_type"):
                vals["line_type"] = self.env.context["default_line_type"]
            # company_id desde plan si no está
            if not vals.get("company_id") and vals.get("plan_id"):
                plan = self.env["cf.payment.plan"].browse(vals["plan_id"])
                if plan.exists() and plan.company_id:
                    vals["company_id"] = plan.company_id.id
            if "registration_type" not in vals:
                vals["registration_type"] = (
                    "automatic"
                    if self.env.context.get("cf_payment_plan_auto_line")
                    else "manual"
                )
        records = super().create(vals_list)
        records._cf_bump_week_to_in_progress_if_line_not_draft()
        return records

    def _cf_bump_week_to_in_progress_if_line_not_draft(self):
        """When any plan line leaves draft, week must be in progress (not draft)."""
        for week in self.mapped("week_id"):
            if not week or week.state != "draft":
                continue
            if any(l.state != "draft" for l in week.line_ids):
                week.write({"state": "in_progress"})

    @api.constrains("line_type", "configuration_id")
    def _check_configuration_required(self):
        for line in self:
            if line.line_type in ("fixed", "invoice") and not line.configuration_id:
                raise UserError(
                    _("Payment rule is required for lines of type '%s'.")
                    % dict(line._fields["line_type"].selection).get(line.line_type, line.line_type)
                )

    @api.constrains("preplan", "line_type")
    def _check_preplan_allowed_line_types(self):
        for line in self:
            if line.preplan and line.line_type not in ("fixed", "invoice", "receivable"):
                raise UserError(
                    _("Pre-plan can only be used on payables (fixed or vendor bill) or receivable (cartera) lines.")
                )

    @api.constrains("date", "week_id")
    def _check_date_in_week_range(self):
        """Restrict line date to the week's date range when week_id is set (manual creation)."""
        for line in self:
            if not line.week_id or not line.date:
                continue
            if line.date < line.week_id.date_start or line.date > line.week_id.date_end:
                raise UserError(
                    _("The payment date must be between %s and %s (week range).")
                    % (line.week_id.date_start, line.week_id.date_end)
                )

    @api.constrains("date", "date_max", "line_type")
    def _check_date_max_vs_payment_date(self):
        for line in self:
            if line.line_type == "receivable" or not line.date_max:
                continue
            if line.date_max < line.date:
                raise UserError(
                    _("Maximum date cannot be before the payment date.")
                )

    def _remove_invoice_from_future_projections(self, lines_with_final_state):
        """
        Cuando una línea pasa a ejecutado, pospuesto o cancelado y tiene move_id,
        elimina esa factura de líneas futuras (borrador o pendiente) en el mismo plan.
        Publica mensaje informativo.
        """
        for line in lines_with_final_state:
            if not line.move_id or not line.plan_id:
                continue
            future_duplicates = self.env["cf.payment.plan.line"].search([
                ("plan_id", "=", line.plan_id.id),
                ("move_id", "=", line.move_id.id),
                ("state", "in", ("draft", "pending")),
                ("date", ">", line.date),
                ("id", "!=", line.id),
            ])
            if not future_duplicates:
                continue
            count = len(future_duplicates)
            inv_name = line.move_id.name or line.move_id.ref or str(line.move_id.id)
            # Permitir eliminación automática incluso si alguna línea ya pasó a pendiente,
            # sin que el usuario pueda borrar manualmente líneas no borrador.
            future_duplicates.with_context(cf_allow_auto_delete_non_draft=True).unlink()
            msg = _(
                "Invoice %s was found in %s future projection(s) (draft/pending) and has been removed."
            ) % (inv_name, count)
            line.message_post(body=msg, message_type="notification")
            _logger.info("Plan CF %s: %s", line.plan_id.name, msg)

    def write(self, vals):
        """Allow writing when line is draft or pending; or when reverting to draft with permission."""
        # When is_collected is set on receivable, set state to executed
        if "is_collected" in vals and vals.get("is_collected"):
            receivable_to_execute = self.filtered(
                lambda l: l.line_type == "receivable" and l.state in ("draft", "pending")
            )
            if receivable_to_execute:
                super(CfPaymentPlanLine, receivable_to_execute).write(
                    dict(vals, state="executed")
                )
                receivable_to_execute._remove_invoice_from_future_projections(
                    receivable_to_execute
                )
                receivable_to_execute._cf_bump_week_to_in_progress_if_line_not_draft()
                rest = self - receivable_to_execute
                return super(CfPaymentPlanLine, rest).write(vals) if rest else True
        # Campos que siempre se pueden editar (incluso en executed/postponed/cancelled)
        always_editable = {"move_id", "name"}

        for line in self:
            if line.state in ("draft", "pending"):
                continue
            if vals.get("state") == "draft" and self.env.user.has_group(
                "cf_cash_flow.group_cf_cash_flow_line_revert"
            ):
                continue
            keys_to_write = set(vals.keys())
            if keys_to_write <= always_editable:
                continue
            raise UserError(
                _("Line in state '%s' cannot be modified. Only draft and pending lines can be edited, "
                  "except for Invoice and Description which are always editable.")
                % dict(line._fields["state"].selection).get(line.state, line.state)
            )
        result = super().write(vals)
        if vals.get("state") and vals["state"] != "draft":
            self._cf_bump_week_to_in_progress_if_line_not_draft()
        # Al cambiar a ejecutado o cancelado: quitar factura de proyecciones futuras.
        # Para pospuesto NO se eliminan proyecciones futuras, se mantiene el flujo original.
        new_state = vals.get("state")
        if new_state in ("executed", "cancelled"):
            updated = self.filtered(
                lambda l: l.state == new_state and l.move_id
            )
            if updated:
                updated._remove_invoice_from_future_projections(updated)
        return result

    def unlink(self):
        """Only allow deleting lines in draft state."""
        # Permitir eliminación técnica desde procesos automáticos específicos.
        if not self.env.context.get("cf_allow_auto_delete_non_draft"):
            non_draft = self.filtered(lambda l: l.state != "draft")
            if non_draft:
                raise UserError(
                    _("Cannot delete lines that are not in draft (pending, executed, postponed or cancelled).")
                )
        return super().unlink()

    def action_set_executed(self):
        """Open wizard to assign bank accounts before executing.
        Works for payables (fixed, invoice) and receivables (cartera)."""
        lines = self.filtered(
            lambda l: l.state in ("draft", "pending")
            and l.line_type in ("fixed", "invoice", "receivable")
        )
        if not lines:
            return
        payables = lines.filtered(lambda l: l.line_type in ("fixed", "invoice"))
        receivables = lines.filtered(lambda l: l.line_type == "receivable")
        name = _("Execute payments") if payables else _("Record collections")
        if payables and receivables:
            name = _("Execute payments / Record collections")
        ctx = {"default_payment_line_ids": lines.ids}
        view_id = False
        if receivables and not payables:
            view_id = self.env.ref(
                "cf_cash_flow.view_cf_payment_plan_execute_wizard_form_cartera",
                raise_if_not_found=False,
            )
            view_id = view_id.id if view_id else False
        act = {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "cf.payment.plan.execute.wizard",
            "view_mode": "form",
            "target": "new",
            "context": ctx,
        }
        if view_id:
            act["view_id"] = view_id
        return act

    def action_set_postponed(self):
        for line in self:
            if line.state not in ("draft", "pending"):
                continue
            next_date = line.date + timedelta(days=7)
            plan = line.plan_id
            next_week = plan.week_ids.filtered(
                lambda w: w.date_start <= next_date <= w.date_end
            )[:1]
            if not next_week:
                monday = plan._week_monday(next_date)
                sunday = monday + timedelta(days=6)
                next_week = self.env["cf.payment.plan.week"].create({
                    "plan_id": plan.id,
                    "date_start": monday,
                    "date_end": sunday,
                })
            copy_vals = {
                "plan_id": plan.id,
                "week_id": next_week.id,
                "date": next_date,
                "configuration_id": line.configuration_id.id if line.configuration_id else False,
                "partner_id": line.partner_id.id or False,
                "company_id": line.company_id.id,
                "currency_id": line.currency_id.id,
                "amount": line.amount,
                "line_type": line.line_type,
                "move_id": line.move_id.id if line.move_id else False,
                "name": line.name,
                "state": "pending",
                "is_collected": line.is_collected if line.line_type == "receivable" else False,
                "bank_account_id": line.bank_account_id.id if line.bank_account_id else False,
                "registration_type": line.registration_type,
                "date_max": line.date_max,
            }
            line.env["cf.payment.plan.line"].create(copy_vals)
            line.write({"state": "postponed"})

    def action_set_cancelled(self):
        for line in self:
            if line.state not in ("draft", "pending"):
                continue
            line.write({"state": "cancelled"})

    def action_noop(self):
        """No-op for placeholder button when line is completed (keeps column layout)."""
        return True

    def _cf_find_postpone_successor_line(self):
        """Línea pendiente creada en la semana siguiente al posponer (misma huella que action_set_postponed)."""
        self.ensure_one()
        if self.state != "postponed":
            return self.env["cf.payment.plan.line"]
        next_date = self.date + timedelta(days=7)
        if not self.plan_id:
            return self.env["cf.payment.plan.line"]
        next_week = self.plan_id.week_ids.filtered(
            lambda w: w.date_start <= next_date <= w.date_end
        )[:1]
        domain = [
            ("plan_id", "=", self.plan_id.id),
            ("id", "!=", self.id),
            ("state", "=", "pending"),
            ("date", "=", next_date),
            ("line_type", "=", self.line_type),
            ("amount", "=", self.amount),
            ("configuration_id", "=", self.configuration_id.id if self.configuration_id else False),
            ("partner_id", "=", self.partner_id.id if self.partner_id else False),
            ("move_id", "=", self.move_id.id if self.move_id else False),
        ]
        Line = self.env["cf.payment.plan.line"]
        if next_week:
            found = Line.search(domain + [("week_id", "=", next_week.id)], limit=1)
            if found:
                return found
        return Line.search(domain, limit=1)

    def action_reset_line_to_draft(self):
        """Allow reverting to draft only with special permission (group).

        Removes bank allocation lines (execute wizard breakdown) so the line can be
        re-executed cleanly for both payable and receivable lines.
        If the week was «complete», it returns to «in progress» (coherent with draft lines).
        Receivable lines clear «collected» when going back to draft.
        If the line was postponed, removes the pending copy in the following week.
        """
        if not self.env.user.has_group("cf_cash_flow.group_cf_cash_flow_line_revert"):
            raise UserError(
                _("You do not have permission to revert plan lines to draft.")
            )
        weeks_to_reopen = self.env["cf.payment.plan.week"]
        for line in self:
            if line.state not in ("pending", "executed", "postponed", "cancelled"):
                continue
            if line.state == "postponed":
                successor = line._cf_find_postpone_successor_line()
                if successor:
                    successor.with_context(cf_allow_auto_delete_non_draft=True).unlink()
                    _logger.info(
                        "Plan CF: al volver a borrador línea pospuesta %s, eliminada proyección pendiente %s (semana siguiente).",
                        line.id,
                        successor.id,
                    )
            if line.bank_allocation_ids:
                # sudo: revert group may not have unlink on allocation model
                line.bank_allocation_ids.sudo().unlink()
            line.write({"state": "draft", "is_collected": False})
            if line.week_id and line.week_id.state == "complete":
                weeks_to_reopen |= line.week_id
        if weeks_to_reopen:
            weeks_to_reopen.with_context(cf_from_line_revert_to_draft=True).sudo().write(
                {"state": "in_progress"}
            )
