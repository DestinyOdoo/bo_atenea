# -*- coding: utf-8 -*-
import logging
import re
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import create_model_table, table_exists
from odoo.tools.float_utils import float_compare, float_is_zero

_logger = logging.getLogger(__name__)


class CfPaymentPlan(models.Model):
    """Projected payment plan for a date range."""

    _name = "cf.payment.plan"
    _description = "Cash Flow Payment Plan"
    _inherit = ["mail.thread", "mail.activity.mixin"]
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
        tracking=True,
    )
    date_end = fields.Date(
        string="End date",
        required=True,
        tracking=True,
    )
    configuration_ids = fields.Many2many(
        comodel_name="cf.payment.configuration",
        relation="cf_payment_plan_configuration_rel",
        column1="plan_id",
        column2="configuration_id",
        string="Payment configurations",
        tracking=True,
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
        domain=[("line_type", "in", ("fixed", "invoice")), ("is_omitted", "=", False)],
        string="Payable lines",
        help="Projections and vendor bills.",
    )
    receivable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="plan_id",
        domain=[("line_type", "=", "receivable"), ("is_omitted", "=", False)],
        string="Receivable lines",
        help="Customer invoices (receivables).",
    )
    omitted_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        compute="_compute_omitted_line_ids",
        string="Omitted lines",
        help="Lines that would have been deleted are kept here with the omission reason.",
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

    @api.depends("line_ids", "line_ids.is_omitted")
    def _compute_omitted_line_ids(self):
        for plan in self:
            plan.omitted_line_ids = plan.line_ids.filtered("is_omitted")

    @api.depends("week_ids", "week_ids.bank_balance_ids")
    def _compute_bank_balance_ids(self):
        for plan in self:
            plan.bank_balance_ids = self.env["cf.payment.plan.week.bank.balance"].search(
                [("week_id", "in", plan.week_ids.ids)]
            )

    @api.depends("line_ids.state", "line_ids.is_omitted")
    def _compute_can_regenerate_plan(self):
        for plan in self:
            active = plan.line_ids.filtered(lambda l: not l.is_omitted)
            plan.can_regenerate_plan = all(
                line.state == "draft" for line in active
            )

    @api.depends("line_ids.amount", "line_ids.is_omitted")
    def _compute_total_amount(self):
        for plan in self:
            plan.total_amount = sum(
                plan.line_ids.filtered(lambda l: not l.is_omitted).mapped("amount")
            )

    def _cf_log_user_action(self, body):
        """Post a chatter note for a user-triggered action."""
        for rec in self:
            rec.message_post(
                body=body,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )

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
        Las líneas automáticas en borrador se reutilizan si no cambiaron; si cambiaron
        se omiten y se crea la nueva. Manual y no borrador se respetan.
        Con contexto cf_plan_date_from solo se afectan líneas desde esa fecha.
        Las líneas creadas aquí llevan registration_type=automatic (cf_payment_plan_auto_line).
        Las semanas en estado «complete» no se modifican; las líneas nuevas con fecha
        en una semana cerrada se crean en la siguiente semana abierta del plan."""
        for plan in self:
            kept_ids = []
            plan = plan.with_context(
                cf_payment_plan_auto_line=True,
                cf_generation_kept_line_ids=kept_ids,
            )
            date_start, date_end = plan._get_generation_date_range()
            from_date = date_start if self.env.context.get("cf_plan_date_from") else None
            _logger.info(
                "Generando plan CF %s (%s - %s) para compañía %s",
                plan.name,
                date_start,
                date_end,
                plan.company_id.id,
            )
            plan._check_dates()
            plan._clear_existing_lines(from_date=from_date)
            configurations = plan._get_configurations_for_plan()
            plan._generate_lines_from_configurations(configurations)
            plan._generate_lines_from_salary_percentages(configurations)
            plan._generate_lines_from_accounts(configurations)
            plan._generate_lines_from_vendor_bills(configurations)
            plan._generate_lines_from_receivables()
            plan._cf_apply_client_linked_vendor_schedule()
            plan._omit_stale_draft_automatic_lines(from_date=from_date)
            plan._assign_lines_to_weeks()
            plan._fill_bank_balances_for_weeks()
            self.env.flush_all()  # Ensure new_balance computed before propagation
            plan._propagate_initial_balances_from_previous_week()
            plan._cf_log_user_action(_(
                "User %(user)s generated the plan from %(start)s to %(end)s."
            ) % {
                "user": self.env.user.display_name,
                "start": date_start,
                "end": date_end,
            })

    def action_regenerate_from_date(self):
        """Open wizard to regenerate plan lines from a given date onward."""
        self.ensure_one()
        self._cf_log_user_action(_(
            "User %(user)s opened regenerate-from-date."
        ) % {"user": self.env.user.display_name})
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
            lambda l: not l.is_omitted
            and (l.state != "draft" or l.registration_type == "manual")
        )

    def _cf_natural_payment_date_for_ref(self, config, ref_date):
        """Fecha natural de la cuota que contiene ref_date (ej. 12 jul → 5 jul)."""
        self.ensure_one()
        if not config or not ref_date:
            return ref_date
        if config.recurrence_type == "once":
            return config.start_date or ref_date
        range_start = ref_date - relativedelta(months=14)
        range_end = ref_date + relativedelta(months=14)
        prev_date = None
        for payment_date in config._iter_projected_dates(range_start, range_end):
            if payment_date > ref_date:
                return prev_date if prev_date is not None else payment_date
            prev_date = payment_date
        return prev_date or ref_date

    def _cf_obligation_window(self, config, ref_date):
        """Ventana [inicio, fin) de la cuota: desde la fecha natural hasta la siguiente.

        Sirve para «ya se pagó» / ejecutado: quitar proyecciones de semanas
        siguientes de la misma cuota (posposiciones), sin tocar el mes siguiente.
        """
        self.ensure_one()
        if not ref_date:
            return (None, None)
        if not config:
            return (ref_date, ref_date + timedelta(days=7))
        if config.recurrence_type == "once":
            natural = config.start_date or ref_date
            return (natural, natural + relativedelta(years=100))
        natural = self._cf_natural_payment_date_for_ref(config, ref_date)
        if not natural:
            natural = ref_date
        next_natural = None
        for payment_date in config._iter_projected_dates(
            natural + timedelta(days=1),
            natural + relativedelta(months=14),
        ):
            if payment_date > natural:
                next_natural = payment_date
                break
        if not next_natural:
            next_natural = natural + relativedelta(months=1)
        return (natural, next_natural)

    def _cf_should_skip_config_projection(
        self, config, payment_date, line_name=None, blocking_lines=None
    ):
        """True si no se debe proyectar (config, fecha).

        - Hueco exacto (config+fecha) ya bloqueado (no borrador / manual).
        - Cuota ya liquidada («ya se pagó» / ejecutado) en la misma ventana
          de obligación (ej. pagaron el 12 tras posponer el 5 → no regenerar
          el 5 ni copias de esa cuota; el 5 del mes siguiente sí).
        - Tras resolver fecha en semana cerrada, valida también la fecha efectiva.
        """
        self.ensure_one()
        if not config or not payment_date:
            return False
        blocking_lines = blocking_lines or self._cf_generation_blocking_lines()

        def _same_obligation(line):
            if line.configuration_id != config:
                return False
            if line_name and line.name != line_name:
                return False
            return True

        if blocking_lines.filtered(
            lambda l: _same_obligation(l) and l.date == payment_date
        ):
            return True

        window_start, window_end = self._cf_obligation_window(config, payment_date)
        if window_start and window_end:
            settled = blocking_lines.filtered(
                lambda l: _same_obligation(l)
                and l.state in ("paid_previously", "executed")
            )
            for settled_line in settled:
                settled_start, settled_end = self._cf_obligation_window(
                    config, settled_line.date
                )
                if settled_start == window_start:
                    return True
                if settled_start and settled_end and settled_start <= payment_date < settled_end:
                    return True

        effective_date = self._resolve_line_date_for_generation(payment_date)
        if effective_date and effective_date != payment_date:
            if blocking_lines.filtered(
                lambda l: _same_obligation(l) and l.date == effective_date
            ):
                return True
        return False

    def _cf_should_skip_move_projection(self, move):
        """True si la factura ya está bloqueada en el plan (manual o no borrador)."""
        self.ensure_one()
        if not move:
            return False
        return bool(self._cf_generation_blocking_lines().filtered(
            lambda l: l.move_id == move
        ))

    def _clear_existing_lines(self, from_date=None):
        """Omits receivable lines incorrectly linked to vendor bills.
        Draft automatic projections are reused or replaced in _create_plan_line."""
        self.ensure_one()
        invalid_receivables = self.line_ids.filtered(
            lambda l: not l.is_omitted
            and l.line_type == "receivable"
            and l.move_id
            and l.move_id.move_type in ("in_invoice", "in_refund")
            and not self._line_touches_complete_week(l)
        )
        if invalid_receivables:
            _logger.info(
                "Omitting %s invalid receivable lines (vendor bills) of plan CF %s",
                len(invalid_receivables),
                self.name,
            )
            invalid_receivables.with_context(
                cf_omit_reason=_(
                    "Plan generation: receivable line linked to a vendor bill."
                ),
                cf_omit_source="generation",
            ).unlink()

    def _cf_track_generated_line(self, line):
        """Remember lines kept or created in this generation run."""
        if not line:
            return
        kept = self.env.context.get("cf_generation_kept_line_ids")
        if isinstance(kept, list):
            kept.append(line.id)

    def _cf_find_reusable_generation_line(self, vals):
        """Draft automatic line with the same identity (rule, date, invoice, name)."""
        self.ensure_one()
        domain = [
            ("plan_id", "=", self.id),
            ("is_omitted", "=", False),
            ("state", "=", "draft"),
            ("registration_type", "=", "automatic"),
            ("line_type", "=", vals.get("line_type")),
            ("date", "=", vals.get("date")),
            ("configuration_id", "=", vals.get("configuration_id") or False),
            ("move_id", "=", vals.get("move_id") or False),
            ("name", "=", vals.get("name") or False),
        ]
        from_date = self.env.context.get("cf_plan_date_from")
        if from_date:
            domain.append(("date", ">=", from_date))
        lines = self.env["cf.payment.plan.line"].search(domain, order="id")
        return lines.filtered(lambda l: not self._line_touches_complete_week(l))[:1]

    def _cf_generation_line_values_equal(self, line, vals):
        """True if projected data matches the existing line (nothing to replace)."""
        currency = line.currency_id
        if not currency and vals.get("currency_id"):
            currency = self.env["res.currency"].browse(vals["currency_id"])
        rounding = currency.rounding if currency else 0.01
        if float_compare(line.amount, vals.get("amount") or 0.0, precision_rounding=rounding) != 0:
            return False
        if (line.partner_id.id or False) != (vals.get("partner_id") or False):
            return False
        if (line.currency_id.id or False) != (vals.get("currency_id") or False):
            return False
        if (line.company_id.id or False) != (vals.get("company_id") or False):
            return False
        return True

    def _omit_stale_draft_automatic_lines(self, from_date=None):
        """Omit draft automatic lines that were not reused and are no longer projected."""
        self.ensure_one()
        kept_ids = set(self.env.context.get("cf_generation_kept_line_ids") or [])

        def _stale(line):
            if line.is_omitted or line.id in kept_ids:
                return False
            if self._line_touches_complete_week(line):
                return False
            if line.state != "draft" or line.registration_type != "automatic":
                return False
            if from_date and line.date and line.date < from_date:
                return False
            return True

        to_omit = self.line_ids.filtered(_stale)
        if to_omit:
            _logger.info(
                "Omitting %s stale draft automatic lines of plan CF %s (from %s)",
                len(to_omit),
                self.name,
                from_date or "start",
            )
            to_omit.with_context(
                cf_omit_reason=_(
                    "Plan generation: this projection is no longer generated."
                ),
                cf_omit_source="generation",
            ).unlink()
        # Full generate only: do not drop weeks before from_date (bank balances).
        if not from_date:
            empty_weeks = self.week_ids.filtered(
                lambda w: not w.line_ids.filtered(lambda l: not l.is_omitted)
                and w.state != "complete"
            )
            if empty_weeks:
                empty_weeks.unlink()
                self.invalidate_recordset(["week_ids"])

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

    def _cf_ensure_plan_covers_date(self, payment_date):
        """Extend date_end so a bridge target (e.g. client+7) fits in the plan."""
        self.ensure_one()
        if not payment_date or not self.date_end:
            return
        week_end = self._week_monday(payment_date) + timedelta(days=6)
        if week_end > self.date_end:
            self.with_context(cf_from_client_vendor_bridge=True).write({
                "date_end": week_end,
            })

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
        vals.setdefault("registration_type", "automatic")
        # Doble chequeo tras resolver fecha (p. ej. semana cerrada → lunes siguiente).
        config = vals.get("configuration_id") and self.env["cf.payment.configuration"].browse(
            vals["configuration_id"]
        )
        move = vals.get("move_id") and self.env["account.move"].browse(vals["move_id"])
        if move and self._cf_should_skip_move_projection(move):
            return self.env["cf.payment.plan.line"]
        if config and self._cf_should_skip_config_projection(
            config, effective_date, line_name=vals.get("name")
        ):
            return self.env["cf.payment.plan.line"]
        existing = self._cf_find_reusable_generation_line(vals)
        if existing:
            if self._cf_generation_line_values_equal(existing, vals):
                self._cf_track_generated_line(existing)
                return existing
            existing.with_context(
                cf_omit_reason=_(
                    "Plan generation: projection data changed; replaced by a new line."
                ),
                cf_omit_source="generation",
            ).unlink()
        line = self.env["cf.payment.plan.line"].create(vals)
        self._cf_track_generated_line(line)
        return line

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
            if line.is_omitted:
                continue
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
                    if self._cf_should_skip_config_projection(
                        config, payment_date, blocking_lines=blocking_lines
                    ) or not fixed_amount:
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
                    if self._cf_should_skip_config_projection(
                        config, payment_date, blocking_lines=blocking_lines
                    ):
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
                    if self._cf_should_skip_config_projection(
                        config,
                        payment_date,
                        line_name=line_name,
                        blocking_lines=blocking_lines,
                    ):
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
                if self._cf_should_skip_config_projection(
                    config, payment_date, blocking_lines=blocking_lines
                ):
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
                # No volver a proyectar si la factura ya está en el plan
                # (incluye ya pagado anteriormente / ejecutado / cancelado / pendiente).
                if self._cf_should_skip_move_projection(bill):
                    continue
                amount = bill.amount_residual or bill.amount_total
                # Client invoices win over the vendor bill due date.
                bridge_date = self.env["cf.payment.plan.line"]._cf_vendor_bill_bridge_date(
                    bill
                )
                if bridge_date:
                    self._cf_ensure_plan_covers_date(bridge_date)
                vals = {
                    "plan_id": self.id,
                    "date": bridge_date or bill.invoice_date_due,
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
            if self._cf_should_skip_move_projection(inv):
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

    def _cf_configuration_for_vendor_bill(self, bill):
        """Payment rule for a vendor-bill plan line (same family as use_vendor_bills).

        Prefer a rule for that partner; otherwise a general vendor-bills rule
        of the plan/company. Does not invent fixed/payroll rules.
        """
        self.ensure_one()
        configs = self._get_configurations_for_plan().filtered("use_vendor_bills")
        if not configs:
            configs = self.env["cf.payment.configuration"].search([
                ("company_id", "=", self.company_id.id),
                ("active", "=", True),
                ("use_vendor_bills", "=", True),
            ])
        if not configs:
            return self.env["cf.payment.configuration"]
        if bill.partner_id:
            by_partner = configs.filtered(
                lambda config: config.partner_id == bill.partner_id
            )
            if by_partner:
                return by_partner[:1]
        general = configs.filtered(lambda config: not config.partner_id)
        return (general or configs)[:1]

    def _cf_apply_client_linked_vendor_schedule(self):
        """Extra: schedule vendor bills linked to client invoices through POs.

        Does not replace normal vendor-bill generation. For each posted vendor
        bill on a PO that lists client invoices:
        - target date = max(client collection date + 7 days)
          (with payment terms that date is the last due; without terms it is
          the receivable plan date, or the invoice due/invoice date)
        - if a plan line already exists for the bill, only move its date when
          the line is still open (draft/pending/planeado/parcialmente_ejecutado)
        - if no line exists, create one (even when use_vendor_bills would not)
        Client invoices with no collection date are skipped.
        """
        self.ensure_one()
        PurchaseOrder = self.env["purchase.order"]
        orders = PurchaseOrder.search([
            ("company_id", "=", self.company_id.id),
            ("cf_client_invoice_ids", "!=", False),
            ("state", "!=", "cancel"),
        ])
        if not orders:
            return
        created = 0
        updated = 0
        skipped_no_rule = 0
        for order in orders:
            clients = order.cf_client_invoice_ids.filtered(
                lambda move: move.state == "posted" and move.move_type == "out_invoice"
            )
            target_date = self.env["cf.payment.plan.line"]._cf_client_bridge_vendor_target_date(
                order
            )
            if not target_date:
                continue
            # Keep client+7 even past the current plan end (extend if needed).
            self._cf_ensure_plan_covers_date(target_date)
            # Same closed-week rule as normal generation.
            effective_date = self._resolve_line_date_for_generation(target_date)
            if not effective_date:
                continue
            for bill in order._cf_linked_vendor_bills():
                if bill.payment_state in ("paid", "reversed"):
                    continue
                open_line = self.line_ids.filtered(
                    lambda line: not line.is_omitted
                    and line.line_type == "invoice"
                    and line.move_id == bill
                    and line.state in (
                        "draft", "pending", "planeado", "parcialmente_ejecutado"
                    )
                )[:1]
                if open_line:
                    moved = open_line._cf_reschedule_to_date(
                        effective_date,
                        reason=_(
                            "vínculo orden de compra / factura cliente "
                            "(generar plan) / orden %s"
                        ) % (order.name or order.display_name),
                    )
                    if moved:
                        updated += 1
                    continue
                if self._cf_should_skip_move_projection(bill):
                    # Already projected in a final state: do not recreate.
                    continue
                config = self._cf_configuration_for_vendor_bill(bill)
                if not config:
                    skipped_no_rule += 1
                    _logger.warning(
                        "Plan CF %s: no se creó línea del puente para %s "
                        "(falta una regla de pago con 'Usar facturas de proveedor').",
                        self.name,
                        bill.display_name,
                    )
                    continue
                amount = bill.amount_residual or bill.amount_total
                vals = {
                    "plan_id": self.id,
                    "date": effective_date,
                    "configuration_id": config.id,
                    "partner_id": bill.partner_id.id,
                    "company_id": self.company_id.id,
                    "currency_id": bill.currency_id.id,
                    "amount": amount,
                    "line_type": "invoice",
                    "move_id": bill.id,
                    "name": _("Proveedor (vía factura cliente): %s") % (
                        bill.name or bill.ref or ""
                    ),
                }
                line = self._create_plan_line(vals)
                if line:
                    line._cf_log_line_event(_(
                        "%(user)s creó %(line)s por vínculo orden de compra / "
                        "factura cliente con fecha %(date)s "
                        "(orden %(order)s)."
                    ) % {
                        "user": self.env.user.display_name,
                        "line": line._cf_line_chatter_label(),
                        "date": effective_date,
                        "order": order.name or order.display_name,
                    })
                    created += 1
        if created or updated or skipped_no_rule:
            _logger.info(
                "Plan CF %s: client-linked vendor schedule created=%s "
                "updated=%s skipped_no_rule=%s.",
                self.name,
                created,
                updated,
                skipped_no_rule,
            )

    def action_confirm(self):
        for plan in self:
            if plan.state != "draft":
                continue
            plan.state = "confirmed"
            plan._cf_log_user_action(_(
                "User %(user)s confirmed the plan."
            ) % {"user": self.env.user.display_name})
            _logger.info("Plan CF %s cambiado a estado 'confirmed'.", plan.name)

    def action_set_done(self):
        for plan in self:
            if plan.state not in ("draft", "confirmed"):
                continue
            plan.state = "done"
            plan._cf_log_user_action(_(
                "User %(user)s marked the plan as done."
            ) % {"user": self.env.user.display_name})
            _logger.info("Plan CF %s cambiado a estado 'done'.", plan.name)

    def action_cancel(self):
        for plan in self:
            plan.state = "cancelled"
            plan._cf_log_user_action(_(
                "User %(user)s cancelled the plan."
            ) % {"user": self.env.user.display_name})
            _logger.info("Plan CF %s cambiado a estado 'cancelled'.", plan.name)

    def action_reset_to_draft(self):
        """Devuelve el plan a borrador (confirmed / done / cancelled). Usa write() para respetar tracking y reglas del ORM."""
        for plan in self:
            if plan.state not in ("confirmed", "done", "cancelled"):
                continue
            plan.write({"state": "draft"})
            plan._cf_log_user_action(_(
                "User %(user)s reset the plan to draft."
            ) % {"user": self.env.user.display_name})
            _logger.info("Plan CF %s devuelto a estado 'draft'.", plan.name)


class CfPaymentPlanWeek(models.Model):
    """Week (Monday–Sunday) within a payment plan; lines are grouped by week."""

    _name = "cf.payment.plan.week"
    _description = "Cash Flow Payment Plan Week"
    _inherit = ["mail.thread", "mail.activity.mixin"]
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
        domain=[("line_type", "in", ("fixed", "invoice")), ("is_omitted", "=", False)],
        string="Payable lines",
        help="Projections and vendor bills.",
    )
    receivable_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        inverse_name="week_id",
        domain=[("line_type", "=", "receivable"), ("is_omitted", "=", False)],
        string="Receivable lines",
        help="Customer invoices (receivables).",
    )
    omitted_line_ids = fields.One2many(
        comodel_name="cf.payment.plan.line",
        compute="_compute_omitted_line_ids",
        string="Omitted lines",
        help="Lines omitted instead of deleted, with the reason.",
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
    preplan_banks_summary = fields.Html(
        string="Bancos disponibles",
        compute="_compute_preplan_banks_summary",
        sanitize=False,
        help="Saldo disponible por cuenta bancaria de la semana. "
             "Solo muestra el número de cuenta; las tarjetas de crédito llevan TC.",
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
        tracking=True,
        help="Draft/In Progress: editable. Complete: all payables and receivables must be executed, postponed, cancelled, processed manually or already paid previously (no draft or pending).",
    )

    def _cf_log_user_action(self, body):
        for rec in self:
            rec.message_post(
                body=body,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )


    @api.depends("line_ids", "line_ids.is_omitted")
    def _compute_omitted_line_ids(self):
        for week in self:
            week.omitted_line_ids = week.line_ids.filtered("is_omitted")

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
            week._cf_log_user_action(_(
                "User %(user)s marked week %(week)s as complete."
            ) % {
                "user": self.env.user.display_name,
                "week": week.display_name,
            })

    def action_reset_week_to_draft(self):
        """Allow reverting week to draft only with special permission."""
        for week in self:
            if not self.env.user.has_group("cf_cash_flow.group_cf_cash_flow_week_revert"):
                raise UserError(
                    _("You do not have permission to revert weeks to draft.")
                )
            week.state = "draft"
            week._cf_log_user_action(_(
                "User %(user)s reset week %(week)s to draft."
            ) % {
                "user": self.env.user.display_name,
                "week": week.display_name,
            })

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

    def _get_payment_day_date(self):
        """Company payment date for this week (from company payment-day setting)."""
        self.ensure_one()
        company = self.plan_id.company_id
        if not company or not self.date_start:
            return False
        return company._cf_get_payment_date_for_week_start(self.date_start)

    def _get_payment_friday(self):
        """Backward-compatible alias of ``_get_payment_day_date``."""
        return self._get_payment_day_date()

    @api.depends("line_ids", "line_ids.is_omitted")
    def _compute_line_count(self):
        for week in self:
            week.line_count = len(week.line_ids.filtered(lambda l: not l.is_omitted))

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
        "line_ids.is_omitted",
    )
    def _compute_week_totals(self):
        for week in self.sorted(key=lambda w: w.date_start or date.min):
            payables = week.line_ids.filtered(
                lambda l: not l.is_omitted and l.line_type in ("fixed", "invoice")
            )
            receivables = week.line_ids.filtered(
                lambda l: not l.is_omitted and l.line_type == "receivable"
            )
            week.total_to_pay = sum(payables.mapped("amount"))
            week.total_to_receive = sum(receivables.mapped("amount"))
            # amount_paid: exclude amounts paid via credit card (only non-credit-card counts)
            amount_paid_total = 0.0
            for line in payables.filtered(lambda l: l.state in ("executed", "paid_previously")):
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

    @api.model
    def _cf_bank_short_label(self, bank):
        """Account number only; append TC for credit cards."""
        if not bank:
            return ""
        number = re.sub(r"\s+", "", bank.acc_number or "").strip()
        if not number:
            number = (bank.acc_number or "").strip() or _("sin cuenta")
        if bank.is_credit_card:
            return _("%s TC") % number
        return number

    @api.depends(
        "bank_balance_ids",
        "bank_balance_ids.bank_account_id",
        "bank_balance_ids.bank_account_id.acc_number",
        "bank_balance_ids.bank_account_id.is_credit_card",
        "bank_balance_ids.new_balance",
        "bank_balance_ids.currency_id",
    )
    def _compute_preplan_banks_summary(self):
        for week in self:
            balances = week.bank_balance_ids.filtered("bank_account_id").sorted(
                key=lambda bal: (
                    1 if bal.bank_account_id.is_credit_card else 0,
                    bal.bank_account_id.acc_number or "",
                    bal.id,
                )
            )
            if not balances:
                week.preplan_banks_summary = False
                continue
            rows = Markup("")
            for bal in balances:
                label = self._cf_bank_short_label(bal.bank_account_id)
                amount = bal.currency_id.format(bal.new_balance) if bal.currency_id else (
                    f"{bal.new_balance:,.2f}"
                )
                rows += Markup(
                    "<tr>"
                    "<td style='padding:4px 16px 4px 0;white-space:nowrap;'>%s</td>"
                    "<td style='padding:4px 0;text-align:right;white-space:nowrap;'>%s</td>"
                    "</tr>"
                ) % (escape(label), escape(amount))
            week.preplan_banks_summary = (
                Markup(
                    "<table class='o_list_table table table-sm table-borderless mb-0' "
                    "style='width:auto;max-width:100%;'>"
                    "<thead><tr>"
                    "<th style='padding:4px 16px 4px 0;'>Cuenta</th>"
                    "<th style='padding:4px 0;text-align:right;'>Disponible</th>"
                    "</tr></thead><tbody>"
                )
                + rows
                + Markup("</tbody></table>")
            )

    def action_open_week_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Lines – %s") % (self.name or _("Week")),
            "res_model": "cf.payment.plan.line",
            "view_mode": "tree,form",
            "domain": [("week_id", "=", self.id), ("is_omitted", "=", False)],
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
            ("planeado", _("Planeado")),
            ("parcialmente_ejecutado", _("Parcialmente Ejecutado")),
            ("executed", _("Executed")),
            ("postponed", _("Postponed")),
            ("cancelled", _("Cancelled")),
            ("processed_manually", _("Processed manually")),
            ("paid_previously", _("Already paid previously")),
        ],
        string="State",
        default="draft",
        required=True,
        tracking=True,
        help="Processed manually: settled outside this plan (same effect as cancel for "
             "generation — the obligation will not reappear as a draft projection).",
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
    scheduled_payment_date = fields.Date(
        string="Scheduled payment date",
        tracking=True,
        copy=False,
        help="Date when the payment/collection is planned to be executed "
             "(company payment day from Cash Flow settings). "
             "Filled by AI when action is Execute.",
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
        tracking=True,
    )
    registration_type = fields.Selection(
        selection=[
            ("automatic", _("Automatically")),
            ("manual", _("Manually")),
        ],
        string="Record type",
        required=True,
        default="manual",
        tracking=True,
        help="Automatically: created by plan generation. Manually: created from the cash flow screens.",
    )
    is_omitted = fields.Boolean(
        string="Omitted",
        default=False,
        copy=False,
        index=True,
        tracking=True,
        help="If set, the line is kept for audit and hidden from cartera/payments instead of being deleted.",
    )
    omit_reason = fields.Text(
        string="Omission reason",
        copy=False,
        tracking=True,
        help="Why this line was omitted (plan generation or a procedure).",
    )
    omit_source = fields.Selection(
        selection=[
            ("generation", "Plan generation"),
            ("procedure", "Procedure"),
            ("user", "User"),
        ],
        string="Omission source",
        copy=False,
        tracking=True,
    )
    omit_date = fields.Datetime(
        string="Omitted on",
        copy=False,
        readonly=True,
    )
    omitted_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Omitted by",
        copy=False,
        readonly=True,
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

    def _register_hook(self):
        res = super()._register_hook()
        self._cf_ensure_bank_return_wizard_access()
        self._cf_ensure_bank_return_buttons()
        self._cf_ensure_draft_subpayment_button()
        self._cf_ensure_no_reset_draft_when_postponed()
        self._cf_ensure_view_subpayments_includes_pending()
        self._cf_ensure_postpone_wizard_buttons()
        return res

    def _cf_ensure_postpone_wizard_buttons(self):
        """Postpone buttons open the date window, also on stored (stale) views."""
        views = self.env["ir.ui.view"].sudo().search([
            ("model", "in", ["cf.payment.plan", "cf.payment.plan.line", "cf.payment.plan.week"]),
        ])
        for view in views:
            arch = view.arch_db or ""
            if 'name="action_set_postponed"' not in arch:
                continue
            view.write({"arch_db": arch.replace(
                'name="action_set_postponed"', 'name="action_open_postpone_wizard"'
            )})

    def _cf_ensure_no_reset_draft_when_postponed(self):
        """Hide To draft on postponed lines in stored views (stale arch in DB)."""
        pattern = re.compile(
            r'(<button\b[^>]*name="action_reset_line_to_draft"[^>]*?)'
            r'invisible="([^"]*)"',
            re.S,
        )
        pattern_before = re.compile(
            r'(<button\b[^>]*?)invisible="([^"]*)"'
            r'([^>]*name="action_reset_line_to_draft")',
            re.S,
        )

        def _patch(expr):
            if "postponed" in expr:
                return expr
            if expr.strip() == "state == 'draft'":
                return "state in ('draft', 'postponed')"
            if expr.strip().startswith("state == 'draft' or "):
                return "state in ('draft', 'postponed') or " + expr.strip()[len("state == 'draft' or "):]
            return "state == 'postponed' or (%s)" % expr

        views = self.env["ir.ui.view"].sudo().search([
            ("model", "in", ["cf.payment.plan", "cf.payment.plan.line", "cf.payment.plan.week"]),
        ])
        for view in views:
            arch = view.arch_db or ""
            if "action_reset_line_to_draft" not in arch:
                continue
            updated = pattern.sub(
                lambda m: '%sinvisible="%s"' % (m.group(1), _patch(m.group(2))),
                arch,
            )
            updated = pattern_before.sub(
                lambda m: '%sinvisible="%s"%s' % (m.group(1), _patch(m.group(2)), m.group(3)),
                updated,
            )
            if updated != arch:
                view.write({"arch_db": updated})

    def _cf_ensure_draft_subpayment_button(self):
        """Show Ver subpagos after the line goes back to draft.

        The stored week and line forms can still hide that button unless the
        state is planned, partial or executed.
        """
        old = "state not in ('planeado', 'parcialmente_ejecutado', 'executed')"
        new = "state not in ('draft', 'planeado', 'parcialmente_ejecutado', 'executed')"
        views = self.env["ir.ui.view"].sudo().search([
            ("model", "in", ["cf.payment.plan.line", "cf.payment.plan.week"]),
        ])
        for view in views:
            arch = view.arch or ""
            if "action_view_subpayments" not in arch or old not in arch:
                continue
            view.write({"arch": arch.replace(old, new)})
        self._cf_ensure_partial_postpone_button()

    def _cf_ensure_partial_postpone_button(self):
        """Show Postpone on partially executed payment lines in stored views."""
        old = "state not in ('draft', 'pending')"
        new = "state not in ('draft', 'pending', 'parcialmente_ejecutado')"
        views = self.env["ir.ui.view"].sudo().search([
            ("model", "in", ["cf.payment.plan.line", "cf.payment.plan.week"]),
        ])
        for view in views:
            arch = view.arch or ""
            if "action_set_postponed" not in arch or old not in arch:
                continue
            if new in arch:
                continue
            updated = arch
            # Only touch postpone buttons, not Cancel / Processed manually.
            updated = updated.replace(
                'name="action_set_postponed" type="object" string="Postpone" icon="fa-calendar-plus-o" class="btn-link"\n'
                '                                            invisible="state not in (\'draft\', \'pending\')"',
                'name="action_set_postponed" type="object" string="Postpone" icon="fa-calendar-plus-o" class="btn-link"\n'
                '                                            invisible="state not in (\'draft\', \'pending\', \'parcialmente_ejecutado\')"',
            )
            updated = updated.replace(
                'name="action_set_postponed" string="Postpone (next week)" type="object" class="btn-secondary"\n'
                '                            invisible="is_omitted or state not in (\'draft\', \'pending\')"',
                'name="action_set_postponed" string="Postpone (next week)" type="object" class="btn-secondary"\n'
                '                            invisible="is_omitted or state not in (\'draft\', \'pending\', \'parcialmente_ejecutado\')"',
            )
            # Compact / already rewritten arches.
            if 'name="action_set_postponed"' in updated and old in updated:
                parts = updated.split('name="action_set_postponed"')
                rebuilt = [parts[0]]
                for part in parts[1:]:
                    if old in part and new not in part.split("/>", 1)[0]:
                        head, tail = part.split("/>", 1)
                        head = head.replace(old, new, 1)
                        part = head + "/>" + tail
                    rebuilt.append(part)
                updated = 'name="action_set_postponed"'.join(rebuilt)
            if updated != arch:
                view.write({"arch": updated})

    def _cf_ensure_bank_return_wizard_access(self):
        """Open the return wizard even if the module update did not load its access.

        Without an ir.model.access row, Odoo reports that no group allows the
        operation. A row with an empty group applies to every user.
        """
        cr = self.env.cr
        wizard_name = "cf.payment.plan.line.bank.return.wizard"
        if not table_exists(cr, "cf_payment_plan_line_bank_return_wizard"):
            create_model_table(
                cr,
                "cf_payment_plan_line_bank_return_wizard",
                "Devolución de subpago por el banco",
                [
                    ("allocation_id", "int4", "Subpago"),
                    ("reason", "text", "Razón"),
                    ("create_uid", "int4", "Created by"),
                    ("create_date", "timestamp", "Created on"),
                    ("write_uid", "int4", "Last Updated by"),
                    ("write_date", "timestamp", "Last Updated on"),
                ],
            )
        cr.execute(
            """
            ALTER TABLE cf_payment_plan_line_bank_allocation
            ADD COLUMN IF NOT EXISTS return_reason text
            """
        )
        Model = self.env["ir.model"].sudo().with_context(install_mode=True)
        model = Model.search([("model", "=", wizard_name)], limit=1)
        if not model:
            model = Model.create({
                "name": "Devolución de subpago por el banco",
                "model": wizard_name,
                "state": "base",
                "transient": True,
                "order": "id",
            })
        Access = self.env["ir.model.access"].sudo()
        if not Access.search([
            ("model_id", "=", model.id),
            ("group_id", "=", False),
            ("perm_create", "=", True),
        ], limit=1):
            Access.create({
                "name": "cf.payment.plan.line.bank.return.wizard.all",
                "model_id": model.id,
                "perm_read": True,
                "perm_write": True,
                "perm_create": True,
                "perm_unlink": True,
            })
        if not self.env["ir.ui.view"].sudo().search([
            ("model", "=", wizard_name),
            ("type", "=", "form"),
        ], limit=1):
            self.env["ir.ui.view"].sudo().create({
                "name": "cf.payment.plan.line.bank.return.wizard.form",
                "model": wizard_name,
                "type": "form",
                "arch": """
                    <form string="Devuelto por el banco">
                        <group>
                            <field name="allocation_id" invisible="1"/>
                            <field name="reason" placeholder="¿Por qué devolvió el banco este pago?"/>
                        </group>
                        <footer>
                            <button name="action_confirm" string="Confirmar" type="object" class="btn-primary"/>
                            <button string="Cancelar" class="btn-secondary" special="cancel"/>
                        </footer>
                    </form>
                """,
            })
        self.env.registry.clear_cache()

    def _cf_ensure_bank_return_buttons(self):
        """The stored subpayment screen can still be the old table.

        Add the return button there, the same way the payment-line buttons
        are shown, even when the module update did not refresh the view.
        """
        button = (
            '<button name="action_bank_return" type="object" '
            'string="Devuelto por el banco" icon="fa-reply" class="btn-link" '
            'invisible="state != \'ejecutado\'"/>'
        )
        reason_field = '<field name="return_reason" string="Razón" readonly="1"/>'
        self.env.cr.execute(
            """
            SELECT 1
              FROM information_schema.columns
             WHERE table_name = 'cf_payment_plan_line_bank_allocation'
               AND column_name = 'return_reason'
            """
        )
        has_reason_column = bool(self.env.cr.fetchone())
        for xmlid in (
            "cf_cash_flow.view_cf_payment_line_subpayment_form",
            "cf_cash_flow.view_cf_payment_plan_line_form",
        ):
            view = self.env.ref(xmlid, raise_if_not_found=False)
            if not view:
                continue
            arch = view.arch or ""
            if "</tree>" not in arch:
                continue
            updated = arch
            show_reason = xmlid == "cf_cash_flow.view_cf_payment_line_subpayment_form"
            if "action_bank_return" not in updated:
                updated = updated.replace("</tree>", button + "</tree>", 1)
            if show_reason and has_reason_column and "return_reason" not in updated:
                if "action_bank_return" in updated:
                    updated = updated.replace(
                        '<button name="action_bank_return"',
                        reason_field + '<button name="action_bank_return"',
                        1,
                    )
                else:
                    updated = updated.replace("</tree>", reason_field + "</tree>", 1)
            if not show_reason and "return_reason" in updated:
                updated = updated.replace(reason_field, "")
            if updated != arch:
                view.sudo().write({"arch": updated})

    def _cf_ensure_subpayment_form_chatter(self):
        """The installed form can still be the old table-only arch.

        Put the chatter on that view before opening it, so the history shows
        even when the module update did not refresh the screen.
        """
        view = self.env.ref("cf_cash_flow.view_cf_payment_line_subpayment_form")
        arch = view.arch or ""
        if "oe_chatter" in arch or "</form>" not in arch:
            return view
        chatter = """
            <div class="oe_chatter">
                <field name="message_follower_ids"/>
                <field name="activity_ids"/>
                <field name="message_ids"/>
            </div>
        """
        view.sudo().write({
            "arch": arch.replace("</form>", chatter + "</form>", 1),
        })
        return view

    def _cf_ensure_view_subpayments_includes_pending(self):
        """Ver subpagos also opens draft and pending lines that were never planned."""
        pattern = re.compile(
            r"state not in \('(?:draft', ')?"
            r"planeado', 'parcialmente_ejecutado', 'executed'(?:, 'postponed')?\)"
        )

        def _with_unplanned(match):
            states = "draft', 'pending', 'planeado', 'parcialmente_ejecutado', 'executed'"
            if "postponed" in match.group(0):
                states += ", 'postponed'"
            return "state not in ('%s')" % states

        views = self.env["ir.ui.view"].sudo().search([
            ("model", "in", ["cf.payment.plan", "cf.payment.plan.line", "cf.payment.plan.week"]),
        ])
        for view in views:
            arch = view.arch_db or ""
            if "action_view_subpayments" not in arch:
                continue
            updated = pattern.sub(_with_unplanned, arch)
            if updated != arch:
                view.write({"arch_db": updated})

    def _cf_subpayment_state_for_line(self):
        """Subpayment state that mirrors the payment line when none exist yet."""
        self.ensure_one()
        return {
            "draft": "borrador",
            "pending": "borrador",
            "cancelled": "borrador",
            "planeado": "planificado",
            "parcialmente_ejecutado": "planificado",
            "executed": "ejecutado",
            "paid_previously": "ejecutado",
            "processed_manually": "ejecutado",
            "postponed": "pospuesto",
        }.get(self.state, "borrador")

    def _cf_ensure_unplanned_subpayment(self):
        """One subpayment for the full amount when the line has none at all."""
        Allocation = self.env["cf.payment.plan.line.bank.allocation"]
        labels = dict(Allocation._fields["state"]._description_selection(self.env))
        for line in self:
            # Onchange reads unsaved (NewId) records: they have nothing to attach to.
            if not isinstance(line.id, int):
                continue
            if (
                line.bank_allocation_ids
                or line.is_omitted
                or line.line_type not in ("fixed", "invoice")
            ):
                continue
            alloc_state = line._cf_subpayment_state_for_line()
            ctx = {
                "cf_skip_subpayment_log": True,
                "cf_skip_parent_sync": True,
                "cf_ensuring_subpayment": True,
                "cf_skip_week_date_check": True,
            }
            if alloc_state == "pospuesto":
                ctx["cf_from_line_postpone"] = True
            Allocation._cf_drop_bank_account_not_null()
            Allocation.with_context(**ctx).sudo().create({
                "payment_line_id": line.id,
                # Sin cuenta: si se copia la de la línea, el saldo del banco
                # suma el monto de la línea y otra vez el del subpago.
                "bank_account_id": False,
                "amount": line.amount or 0.0,
                "schedule_date": line.scheduled_payment_date or line.date,
                "state": alloc_state,
            })
            line.invalidate_recordset(["bank_allocation_ids", "bank_allocation_count"])
            if self.env.context.get("cf_skip_unplanned_subpayment_log"):
                continue
            line._cf_log_line_event(_(
                "El usuario %(user)s dejó un subpago por el monto total (%(amount)s) "
                "de %(line)s en estado %(state)s, porque la línea no tenía subpagos."
            ) % {
                "user": self.env.user.display_name,
                "amount": line.amount or 0.0,
                "line": line._cf_line_chatter_label(),
                "state": labels.get(alloc_state, alloc_state),
            })

    def web_read(self, specification):
        """A line with no subpayments gets one for its full amount when it is opened."""
        saved = self.filtered(lambda line: isinstance(line.id, int))
        if saved and not self.env.context.get("cf_ensuring_subpayment"):
            saved.with_context(
                cf_ensuring_subpayment=True,
                cf_skip_unplanned_subpayment_log=True,
            )._cf_ensure_unplanned_subpayment()
        return super().web_read(specification)

    def action_view_subpayments(self):
        """Open this line's subpayments. Editable while planned, read-only once executed."""
        self.ensure_one()
        if self.state not in (
            "draft", "pending", "planeado", "parcialmente_ejecutado", "executed", "postponed"
        ) or self.line_type not in ("fixed", "invoice"):
            return
        self._cf_ensure_unplanned_subpayment()
        self._cf_ensure_bank_return_buttons()
        view = self._cf_ensure_subpayment_form_chatter()
        return {
            "type": "ir.actions.act_window",
            "name": _("Subpagos"),
            "res_model": "cf.payment.plan.line",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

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
        records.with_context(
            cf_skip_unplanned_subpayment_log=True,
        )._cf_ensure_unplanned_subpayment()
        records._cf_bump_week_to_in_progress_if_line_not_draft()
        records._cf_bridge_invalidate_related_orders()
        if not self.env.context.get("cf_payment_plan_auto_line"):
            for line in records:
                line._cf_log_line_event(_(
                    "User %(user)s added line %(line)s (%(type)s) amount %(amount)s on %(date)s."
                ) % {
                    "user": self.env.user.display_name,
                    "line": line._cf_line_chatter_label(),
                    "type": dict(line._fields["line_type"].selection).get(
                        line.line_type, line.line_type
                    ),
                    "amount": line.amount,
                    "date": line.date or "",
                })
        return records

    def copy(self, default=None):
        """UI duplicates are a user action: mark them as manual so executing
        one split (other bank, same week) does not omit the copy."""
        default = dict(default or {})
        default.setdefault("registration_type", "manual")
        return super().copy(default)

    def _cf_line_same_week(self, other):
        """True if both lines belong to the same plan week."""
        self.ensure_one()
        if not other:
            return False
        if self.week_id and other.week_id:
            return self.week_id == other.week_id
        if not self.date or not other.date or not self.plan_id:
            return False
        return self.plan_id._week_monday(self.date) == self.plan_id._week_monday(other.date)

    def _cf_line_chatter_label(self):
        self.ensure_one()
        return self.name or (
            self.move_id.display_name if self.move_id else _("Line %s") % self.id
        )

    def _cf_log_line_event(self, body):
        """Post line events on the line and its week, never on the plan."""
        for rec in self:
            rec.message_post(
                body=body,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )
            if rec.week_id:
                rec.week_id.message_post(
                    body=body,
                    message_type="notification",
                    subtype_xmlid="mail.mt_note",
                )

    def _cf_bump_week_to_in_progress_if_line_not_draft(self):
        """When any plan line leaves draft, week must be in progress (not draft)."""
        for week in self.mapped("week_id"):
            if not week or week.state != "draft":
                continue
            if any(l.state != "draft" and not l.is_omitted for l in week.line_ids):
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

    @api.constrains("date", "scheduled_payment_date", "week_id")
    def _check_date_in_week_range(self):
        """Payment date and scheduled date must fall inside the line's week."""
        if self.env.context.get("cf_skip_week_date_check"):
            return
        for line in self:
            week = line.week_id
            if not week or not week.date_start or not week.date_end:
                continue
            for value, label in (
                (line.date, _("fecha de pago")),
                (line.scheduled_payment_date, _("fecha de programación")),
            ):
                if value and (value < week.date_start or value > week.date_end):
                    raise UserError(
                        _("La %(label)s (%(value)s) debe estar entre %(start)s y %(end)s "
                          "(días de la semana seleccionada).")
                        % {
                            "label": label,
                            "value": value,
                            "start": week.date_start,
                            "end": week.date_end,
                        }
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
        Cuando una línea pasa a ejecutado, cancelado, procesado manualmente o
        «ya se pagó anteriormente», elimina duplicados futuros (borrador/pendiente):
        misma factura o copia de posposición.

        En «ya se pagó» / ejecutado con regla recurrente: elimina proyecciones de la
        misma cuota hasta la siguiente fecha natural (ej. pospuesto a la semana
        siguiente), sin borrar la cuota del mes siguiente.
        """
        for line in lines_with_final_state:
            if not line.plan_id:
                continue
            future_duplicates = self.env["cf.payment.plan.line"]
            if line.move_id:
                future_duplicates |= self.env["cf.payment.plan.line"].search([
                    ("plan_id", "=", line.plan_id.id),
                    ("move_id", "=", line.move_id.id),
                    ("state", "in", ("draft", "pending")),
                    ("date", ">", line.date),
                    ("id", "!=", line.id),
                ])

            if line.configuration_id and line.state in ("paid_previously", "executed"):
                _window_start, window_end = line.plan_id._cf_obligation_window(
                    line.configuration_id, line.date
                )
                if window_end:
                    domain = [
                        ("plan_id", "=", line.plan_id.id),
                        ("configuration_id", "=", line.configuration_id.id),
                        ("line_type", "=", line.line_type),
                        ("state", "in", ("draft", "pending")),
                        ("date", ">", line.date),
                        ("date", "<", window_end),
                        ("id", "!=", line.id),
                    ]
                    if line.partner_id:
                        domain.append(("partner_id", "=", line.partner_id.id))
                    if line.move_id:
                        domain.append(("move_id", "=", line.move_id.id))
                    else:
                        domain.append(("move_id", "=", False))
                    future_duplicates |= self.env["cf.payment.plan.line"].search(domain)
            elif not line.move_id:
                # Cancelado u otros: solo copia inmediata de posponer (+7 días).
                next_date = line.date + timedelta(days=7)
                future_duplicates |= self.env["cf.payment.plan.line"].search([
                    ("plan_id", "=", line.plan_id.id),
                    ("date", "=", next_date),
                    ("line_type", "=", line.line_type),
                    ("amount", "=", line.amount),
                    ("partner_id", "=", line.partner_id.id if line.partner_id else False),
                    ("configuration_id", "=", line.configuration_id.id if line.configuration_id else False),
                    ("state", "in", ("draft", "pending")),
                    ("id", "!=", line.id),
                ])

            # Cadena de posposición: también buscar por huella +7 aunque la fecha
            # natural de la ventana no coincida (líneas sin configuración).
            if line.state in ("paid_previously", "executed") and not line.configuration_id:
                next_date = line.date + timedelta(days=7)
                future_duplicates |= self.env["cf.payment.plan.line"].search([
                    ("plan_id", "=", line.plan_id.id),
                    ("date", "=", next_date),
                    ("line_type", "=", line.line_type),
                    ("amount", "=", line.amount),
                    ("partner_id", "=", line.partner_id.id if line.partner_id else False),
                    ("configuration_id", "=", False),
                    ("move_id", "=", line.move_id.id if line.move_id else False),
                    ("state", "in", ("draft", "pending")),
                    ("id", "!=", line.id),
                ])

            future_duplicates = future_duplicates.filtered(lambda l: not l.is_omitted)
            # Split payments in the same week (duplicate + other banks): keep
            # manual lines; only omit later automatic projections.
            future_duplicates = future_duplicates.filtered(
                lambda l, executed=line: not (
                    l.registration_type == "manual"
                    and executed._cf_line_same_week(l)
                )
            )
            if not future_duplicates:
                continue
            count = len(future_duplicates)
            if line.move_id:
                label = line.move_id.name or line.move_id.ref or str(line.move_id.id)
            elif line.configuration_id:
                label = line.configuration_id.name
            else:
                label = line.name or str(line.id)
            state_label = dict(line._fields["state"].selection).get(line.state, line.state)
            future_duplicates.with_context(
                cf_omit_reason=_(
                    "Procedure: related line %(label)s was set to '%(state)s'; "
                    "this future draft/pending projection was omitted instead of deleted."
                ) % {"label": label, "state": state_label},
                cf_omit_source="procedure",
            ).unlink()
            msg = _(
                "Invoice/payment %s was found in %s future projection(s) (draft/pending) "
                "and they were omitted (not deleted)."
            ) % (label, count)
            line._cf_log_line_event(msg)
            _logger.info("Plan CF %s: %s", line.plan_id.name, msg)

    def write(self, vals):
        """Allow writing when line is draft or pending; or when reverting to draft with permission."""
        if self.env.context.get("cf_allow_omit_write"):
            result = super().write(vals)
            return result
        log_fields = {
            "name", "date", "date_max", "scheduled_payment_date", "amount", "state",
            "partner_id", "move_id",
            "preplan", "week_id", "configuration_id", "is_collected",
            "registration_type", "bank_account_id",
        }
        old_values = {}
        should_log = (
            not self.env.context.get("cf_skip_line_week_log")
            and not self.env.context.get("cf_payment_plan_auto_line")
            and bool(log_fields.intersection(vals))
        )
        if should_log:
            for line in self:
                old_values[line.id] = {
                    field_name: line[field_name]
                    for field_name in vals
                    if field_name in log_fields
                }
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
                if should_log:
                    receivable_to_execute._cf_log_line_write_changes(vals, old_values)
                rest = self - receivable_to_execute
                if rest:
                    super(CfPaymentPlanLine, rest).write(vals)
                    if should_log:
                        rest._cf_log_line_write_changes(vals, old_values)
                return True
        # El estado se cambia a mano desde la pastilla. La factura y la descripción
        # siguen editables. El reparto también, para marcar Planificado, Ejecutado o Devuelto.
        always_editable = {
            "move_id", "name", "state", "bank_allocation_ids",
            "date", "scheduled_payment_date",
        }
        # El puente OC↔cliente puede mover fecha/semana de líneas ya planeadas
        # o parcialmente ejecutadas sin abrir edición manual completa.
        bridge_reschedule_fields = {
            "date", "scheduled_payment_date", "week_id", "date_max",
        }

        for line in self:
            if line.is_omitted:
                raise UserError(
                    _("Omitted lines cannot be modified. Review them on the Omitted lines page.")
                )
            if line.state in ("draft", "pending"):
                continue
            if line.state == "executed":
                if self.env.context.get("cf_from_executed_button"):
                    continue
                raise UserError(_(
                    "Un pago ejecutado no se puede modificar manualmente. "
                    "Únicamente se puede modificar mediante los botones disponibles."
                ))
            if vals.get("state") == "draft" and self.env.user.has_group(
                "cf_cash_flow.group_cf_cash_flow_line_revert"
            ):
                continue
            keys_to_write = set(vals.keys())
            if keys_to_write <= always_editable:
                continue
            if (
                (
                    self.env.context.get("cf_from_client_vendor_bridge")
                    or self.env.context.get("cf_payment_plan_auto_line")
                )
                and line.state in ("planeado", "parcialmente_ejecutado")
                and keys_to_write <= bridge_reschedule_fields
            ):
                continue
            raise UserError(
                _("Line in state '%s' cannot be modified. Only draft and pending lines can be edited, "
                  "except for Invoice and Description which are always editable.")
                % dict(line._fields["state"].selection).get(line.state, line.state)
            )
        reverting_to_draft = self.browse()
        if vals.get("state") == "draft":
            if self.filtered(lambda line: line.state == "postponed"):
                raise UserError(_(
                    "Un pago pospuesto no se puede pasar a borrador."
                ))
            reverting_to_draft = self.filtered(lambda line: line.state != "draft")
            if "is_collected" not in vals and reverting_to_draft.filtered("is_collected"):
                vals = dict(vals, is_collected=False)
        previous_schedule = {}
        if {"date", "scheduled_payment_date"} & set(vals):
            for line in self:
                previous_schedule[line.id] = line.scheduled_payment_date or line.date
        leaving_planeado = self.browse()
        if vals.get("state") == "executed":
            leaving_planeado = self.filtered(
                lambda line: line.state in ("planeado", "parcialmente_ejecutado")
                and line.line_type in ("fixed", "invoice")
            )
        result = super().write(vals)
        if reverting_to_draft:
            # Every subpayment goes back to borrador, except returned ones.
            reopen = reverting_to_draft.mapped("bank_allocation_ids").filtered(
                lambda alloc: alloc.state not in ("devuelto", "borrador")
            )
            if reopen:
                # Bank files that included them are no longer valid.
                reopen._cf_disable_files_leaving_planificado(include_executed=True)
                reopen.sudo().with_context(
                    cf_skip_parent_sync=True,
                    cf_allow_postponed_alloc_write=True,
                    cf_allow_executed_alloc_write=True,
                ).write({
                    "state": "borrador",
                })
        if leaving_planeado and not self.env.context.get("cf_skip_file_disable_on_execute"):
            leaving_planeado._cf_disable_files_after_manual_execute()
        for line in self:
            if line.id not in previous_schedule:
                continue
            old_schedule = previous_schedule.get(line.id)
            new_schedule = line.scheduled_payment_date or line.date
            if not new_schedule or new_schedule == old_schedule:
                continue
            if line.state not in ("draft", "pending", "planeado", "parcialmente_ejecutado"):
                continue
            # Every subpayment follows the line date, except returned ones
            # (which keep their own date) and postponed ones (locked).
            # Manual edits never move executed subpayments; plan/bridge can.
            followers = line.bank_allocation_ids.filtered(
                lambda alloc: alloc.state not in ("devuelto", "pospuesto")
                and alloc.schedule_date != new_schedule
            )
            if not (
                self.env.context.get("cf_from_client_vendor_bridge")
                or self.env.context.get("cf_payment_plan_auto_line")
                or self.env.context.get("cf_allow_executed_alloc_write")
            ):
                followers = followers.filtered(lambda alloc: alloc.state != "ejecutado")
            if followers:
                followers.with_context(
                    cf_allow_executed_alloc_write=True,
                ).write({"schedule_date": new_schedule})
        if (
            {"date", "scheduled_payment_date"} & set(vals)
            and not self.env.context.get("cf_from_client_vendor_bridge")
        ):
            changed_receivables = self.browse()
            for line in self:
                if line.line_type != "receivable" or line.id not in previous_schedule:
                    continue
                old_schedule = previous_schedule.get(line.id)
                new_schedule = line.scheduled_payment_date or line.date
                if new_schedule and new_schedule != old_schedule:
                    changed_receivables |= line
            if changed_receivables:
                changed_receivables._cf_sync_vendor_schedule_from_client_bridge(
                    reason=_("cambio manual de fecha de factura cliente")
                )
        if should_log:
            self._cf_log_line_write_changes(vals, old_values)
        if vals.get("state") and vals["state"] != "draft":
            self._cf_bump_week_to_in_progress_if_line_not_draft()
        # Estados finales: quitar proyecciones futuras (igual que cancelado).
        new_state = vals.get("state")
        if new_state in ("executed", "cancelled", "processed_manually", "paid_previously"):
            updated = self.filtered(
                lambda l: l.state == new_state
            )
            if updated:
                updated._remove_invoice_from_future_projections(updated)
        if {"amount", "state", "move_id", "is_omitted"} & set(vals):
            self._cf_bridge_invalidate_related_orders()
        return result

    def _cf_bridge_invalidate_related_orders(self):
        """Refresh PO bridge amounts when plan lines consume the shared pocket."""
        moves = self.filtered(
            lambda line: line.line_type == "invoice" and line.move_id
        ).mapped("move_id")
        if not moves:
            return
        PurchaseOrder = self.env["purchase.order"]
        orders = moves.mapped("line_ids.purchase_line_id.order_id")
        orders |= PurchaseOrder.search([
            ("invoice_ids", "in", moves.ids),
            ("company_id", "in", moves.mapped("company_id").ids),
        ])
        orders = orders.filtered(lambda order: order.state != "cancel")
        if orders:
            orders._cf_bridge_invalidate_amounts()
            moves.invalidate_recordset([
                "cf_bridge_quota_company",
                "cf_bridge_quota_available_company",
                "cf_bridge_quota_consumed_company",
            ])

    def _cf_format_chatter_value(self, field_name, value):
        field = self._fields.get(field_name)
        if not field:
            return value if value not in (False, None, "") else _("vacío")
        if field.type == "boolean":
            return _("Yes") if value else _("No")
        if field.type == "many2one":
            return value.display_name if value else _("vacío")
        if field.type == "selection":
            if value in (False, None, ""):
                return _("vacío")
            labels = dict(field._description_selection(self.env))
            return labels.get(value) or value
        if value in (False, None, ""):
            return _("vacío")
        return value

    def _cf_log_line_write_changes(self, vals, old_values):
        log_fields = {
            "name", "date", "date_max", "scheduled_payment_date", "amount", "state",
            "partner_id", "move_id",
            "preplan", "week_id", "configuration_id", "is_collected",
            "registration_type", "bank_account_id",
        }
        for line in self:
            parts = []
            previous = old_values.get(line.id) or {}
            for field_name in vals:
                if field_name not in log_fields:
                    continue
                old = self._cf_format_chatter_value(field_name, previous.get(field_name))
                new = self._cf_format_chatter_value(field_name, line[field_name])
                if old == new:
                    continue
                label = line._fields[field_name].string
                parts.append("%s: %s → %s" % (label, old, new))
            if not parts:
                continue
            line._cf_log_line_event(_(
                "User %(user)s updated line %(line)s: %(changes)s"
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
                "changes": "; ".join(parts),
            })

    def _mark_omitted(self, reason, source="procedure"):
        """Keep the line for audit instead of deleting it."""
        lines = self.filtered(lambda l: not l.is_omitted)
        if not lines:
            return True
        lines.with_context(cf_allow_omit_write=True).write({
            "is_omitted": True,
            "omit_reason": reason,
            "omit_source": source,
            "omit_date": fields.Datetime.now(),
            "omitted_by_id": self.env.uid,
        })
        source_label = dict(self._fields["omit_source"].selection).get(source, source)
        for line in lines:
            line._cf_log_line_event(_(
                "Line %(line)s omitted (%(source)s) by %(user)s. Reason: %(reason)s"
            ) % {
                "line": line._cf_line_chatter_label(),
                "source": source_label,
                "user": self.env.user.display_name,
                "reason": reason,
            })
        return True

    def unlink(self):
        """Never delete payable/receivable lines; omit them with a reason."""
        if self.env.context.get("cf_force_unlink_plan_line"):
            return super().unlink()
        reason = self.env.context.get("cf_omit_reason") or _(
            "Deletion was blocked; the line was omitted so it can be reviewed."
        )
        source = self.env.context.get("cf_omit_source") or "procedure"
        self._mark_omitted(reason, source)
        return True

    def _cf_disable_files_after_manual_execute(self):
        """A file is disabled when one of its payments is moved by hand to Ejecutado."""
        allocations = self.mapped("bank_allocation_ids")
        if allocations:
            allocations._cf_disable_files_leaving_planificado(include_executed=True)

    def action_set_planned(self):
        """Open the payment split window and leave the line as planned."""
        return self.with_context(cf_plan_payment=True).action_set_executed()

    def action_set_executed(self):
        """Open the account window before executing.

        Works for payables (fixed, invoice) and receivables (cartera).
        A planned payment opens the same window so the origin account can
        be chosen again. Confirming marks every subpayment that is not
        returned as Ejecutado.
        """
        planning = bool(self.env.context.get("cf_plan_payment"))
        payable_states = ("draft", "pending") if planning else (
            "draft", "pending", "planeado", "parcialmente_ejecutado",
        )
        lines = self.filtered(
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
        if not lines:
            return
        if not self.env.context.get("cf_bridge_warning_confirmed"):
            warnings = lines._cf_bridge_collect_plan_execute_warnings(planning=planning)
            if warnings:
                wizard = self.env["cf.bridge.warning.wizard"].create({
                    "warning_text": "\n\n".join(warnings),
                    "action_kind": "plan" if planning else "execute",
                    "line_ids": [(6, 0, lines.ids)],
                })
                return self.env["cf.bridge.warning.wizard"]._cf_action_open(wizard)
        return lines._cf_open_plan_or_execute_wizard()

    def _cf_open_plan_or_execute_wizard(self):
        """Open the execute/plan wizard for the given lines (after warnings)."""
        planning = bool(self.env.context.get("cf_plan_payment"))
        payables = self.filtered(lambda l: l.line_type in ("fixed", "invoice"))
        receivables = self.filtered(lambda l: l.line_type == "receivable")
        name = _("Ejecutar pagos") if payables else _("Record collections")
        if payables and receivables:
            name = _("Execute payments / Record collections")
        ctx = {"default_payment_line_ids": self.ids}
        if planning:
            ctx["cf_plan_payment"] = True
            name = _("Planear pagos")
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

    def _cf_bridge_linked_orders_for_move(self, move, move_role):
        """Active (non-cancelled) POs linking this move as client or via vendor bill."""
        PurchaseOrder = self.env["purchase.order"]
        if not move:
            return PurchaseOrder
        if move_role == "client":
            return PurchaseOrder.search([
                ("cf_client_invoice_ids", "in", move.ids),
                ("state", "!=", "cancel"),
                ("company_id", "=", move.company_id.id),
            ])
        # Vendor bill → PO via purchase lines (reliable) and invoice_ids (stored M2M).
        orders = move.line_ids.purchase_line_id.order_id
        if not orders:
            orders = PurchaseOrder.search([
                ("invoice_ids", "in", move.ids),
                ("company_id", "=", move.company_id.id),
            ])
        return orders.filtered(
            lambda order: order.state != "cancel"
            and order.company_id == move.company_id
        )

    @api.model
    def _cf_bridge_uncollected_client_invoices(self, clients):
        """Client invoices that are still not collected.

        Collected when accounting shows them paid or without residual, or when
        a receivable plan line was marked collected or executed. One collected
        client must not keep the warning for the ones already collected.
        """
        clients = clients.filtered(
            lambda move: move.move_type == "out_invoice" and move.state == "posted"
        )
        if not clients:
            return clients
        collected_lines = self.env["cf.payment.plan.line"].search([
            ("move_id", "in", clients.ids),
            ("line_type", "=", "receivable"),
            ("is_omitted", "=", False),
            "|",
            ("is_collected", "=", True),
            ("state", "in", ("executed", "paid_previously", "processed_manually")),
        ])
        collected_ids = set(collected_lines.mapped("move_id").ids)
        paid_states = ("paid", "in_payment", "reversed")

        def _still_open(invoice):
            if invoice.id in collected_ids:
                return False
            if invoice.payment_state in paid_states:
                return False
            rounding = invoice.currency_id.rounding or 0.01
            if float_is_zero(
                invoice.amount_residual or 0.0, precision_rounding=rounding
            ):
                return False
            return True

        return clients.filtered(_still_open)

    def _cf_bridge_collect_plan_execute_warnings(self, planning=False):
        """Non-blocking warnings before Planear / Ejecutar on bridge-related lines."""
        warnings = []
        PurchaseOrder = self.env["purchase.order"]

        def _warn(message, invoices, orders):
            warnings.append(
                PurchaseOrder._cf_bridge_warning_with_refs(
                    message, invoices, orders
                )
            )
        # Batch: several vendor lines in the same action can overdraw one pocket.
        batch_pool_amounts = {}
        for line in self.filtered(
            lambda l: l.line_type == "invoice" and l.move_id
        ):
            bridge_orders = line._cf_bridge_linked_orders_for_move(
                line.move_id, "vendor"
            ).filtered(lambda o: o._cf_posted_client_invoices())
            if not bridge_orders:
                continue
            order = bridge_orders[:1]
            pool = order._cf_bridge_pool_for_order(
                exclude_line_ids=self.ids,
                include_collected=True,
            )
            key = frozenset(pool["clients"].ids)
            if not key:
                continue
            entry = batch_pool_amounts.setdefault(key, {
                "pool": pool,
                "amount": 0.0,
                "lines": self.env["cf.payment.plan.line"],
            })
            entry["amount"] += PurchaseOrder._cf_bridge_line_amount_company(
                line, order.company_id
            )
            entry["lines"] |= line
        for entry in batch_pool_amounts.values():
            pool = entry["pool"]
            currency = pool["currency"]
            rounding = currency.rounding or 0.01
            if float_compare(
                entry["amount"], pool["available"], precision_rounding=rounding
            ) > 0 and len(entry["lines"]) > 1:
                _warn(_(
                    "Si quieres pagar estas facturas juntas necesitas "
                    "%(amount)s, pero el recaudo de los clientes ligados "
                    "solo suma %(pool)s (%(available)s libres). "
                    "No te alcanza."
                ) % {
                    "amount": currency.format(entry["amount"]),
                    "available": currency.format(pool["available"]),
                    "pool": currency.format(pool["pool_total"]),
                }, pool["clients"], pool["orders"])
        for line in self:
            if line.line_type == "invoice" and line.move_id:
                orders = line._cf_bridge_linked_orders_for_move(line.move_id, "vendor")
                bridge_orders = orders.filtered(
                    lambda o: o._cf_posted_client_invoices()
                )
                if bridge_orders:
                    order = bridge_orders[:1]
                    clients = order._cf_posted_client_invoices()
                    pool = order._cf_bridge_pool_for_order(
                        exclude_line_ids=self.ids,
                        include_collected=True,
                    )
                    currency = pool["currency"]
                    rounding = currency.rounding or 0.01
                    cur_name = currency.name or currency.display_name
                    alloc = pool["allocations"].get(line.move_id.id)
                    line_amount = PurchaseOrder._cf_bridge_line_amount_company(
                        line, order.company_id
                    )
                    # One clear money warning (avoid three overlapping messages).
                    if alloc and float_compare(
                        line_amount,
                        alloc["available"],
                        precision_rounding=rounding,
                    ) > 0:
                        if float_compare(
                            alloc["consumed"], 0.0, precision_rounding=rounding
                        ) > 0:
                            _warn(_(
                                "Si quieres pagar esta factura necesitas "
                                "%(need)s; de la parte que le toca del "
                                "recaudo de clientes solo le quedan "
                                "%(have)s (ya usó %(used)s). "
                                "No te alcanza para pagar esta factura."
                            ) % {
                                "need": currency.format(line_amount),
                                "have": currency.format(alloc["available"]),
                                "used": currency.format(alloc["consumed"]),
                            }, clients, bridge_orders)
                        else:
                            # Prefer total client pot when it matches the quota
                            # (single-bill case); otherwise show this bill's share.
                            have_amount = (
                                pool["pool_total"]
                                if float_compare(
                                    pool["pool_total"],
                                    alloc["quota"],
                                    precision_rounding=rounding,
                                ) == 0
                                else alloc["quota"]
                            )
                            _warn(_(
                                "Si quieres pagar esta factura necesitas "
                                "%(need)s, el recaudo de los clientes "
                                "ligados suma %(have)s. No te alcanza "
                                "para pagar esta factura."
                            ) % {
                                "need": currency.format(line_amount),
                                "have": currency.format(have_amount),
                            }, clients, bridge_orders)
                    elif float_compare(
                        line_amount,
                        pool["available"],
                        precision_rounding=rounding,
                    ) > 0:
                        _warn(_(
                            "Si quieres pagar esta factura necesitas "
                            "%(need)s, el recaudo de los clientes ligados "
                            "suma %(have)s. No te alcanza para pagar "
                            "esta factura."
                        ) % {
                            "need": currency.format(line_amount),
                            "have": currency.format(pool["pool_total"]),
                        }, clients, bridge_orders)
                    elif float_compare(
                        pool["over"], 0.0, precision_rounding=rounding
                    ) > 0:
                        _warn(_(
                            "Para pagar los proveedores necesitas "
                            "%(need)s, pero el recaudo de los clientes "
                            "ligados solo suma %(have)s. No te alcanza "
                            "(faltan %(gap)s)."
                        ) % {
                            "need": currency.format(pool["claimed_total"]),
                            "have": currency.format(pool["pool_total"]),
                            "gap": currency.format(pool["over"]),
                        }, clients, bridge_orders)
                    pending_clients = self._cf_bridge_uncollected_client_invoices(
                        clients
                    )
                    if pending_clients:
                        names = ", ".join(
                            inv.name or inv.display_name
                            for inv in pending_clients
                        )
                        _warn(_(
                            "Todavía no has cobrado %(invoices)s. "
                            "Estarías pagando al proveedor antes de tener "
                            "ese recaudo."
                        ) % {"invoices": names}, pending_clients, bridge_orders)
                    if order.cf_bridge_has_mixed_currencies:
                        _warn(_(
                            "Las facturas están en monedas distintas. "
                            "Para compararlas se convierten a %(cur)s."
                        ) % {
                            "cur": cur_name,
                        }, clients, bridge_orders)
                else:
                    pass
            elif line.line_type == "receivable" and line.move_id:
                orders = line._cf_bridge_linked_orders_for_move(line.move_id, "client")
                if not orders:
                    sibling_vendors = self.filtered(
                        lambda l: l.line_type == "invoice" and l.id != line.id
                    )
                    if sibling_vendors:
                        _warn(_(
                            "Este cobro no está ligado a una orden de compra "
                            "y en la misma acción también vas a pagar "
                            "proveedores. Cuidado: podrías estar usando "
                            "dinero de otro pago."
                        ), line.move_id, self.env["purchase.order"])
                else:
                    for order in orders:
                        vendor_bills = order._cf_linked_vendor_bills()
                        vendor_lines = self.env["cf.payment.plan.line"].search([
                            ("move_id", "in", vendor_bills.ids),
                            ("line_type", "=", "invoice"),
                            ("is_omitted", "=", False),
                            ("state", "in", (
                                "planeado", "parcialmente_ejecutado", "executed"
                            )),
                        ], limit=5)
                        pending_self = self._cf_bridge_uncollected_client_invoices(
                            line.move_id
                        )
                        if (
                            vendor_lines
                            and pending_self
                            and line.state in ("draft", "pending", "planeado")
                            and not line.is_collected
                        ):
                            _warn(_(
                                "Todavía no has cobrado %(invoice)s y ya hay "
                                "pagos a proveedor planeados o ejecutados. "
                                "Conviene cobrar primero y pagar después."
                            ) % {
                                "invoice": (
                                    line.move_id.name
                                    or line.move_id.display_name
                                ),
                            }, line.move_id, order)

            if (
                line.line_type == "invoice"
                and line.move_id
                and not line._cf_bridge_linked_orders_for_move(
                    line.move_id, "vendor"
                ).filtered(lambda o: o._cf_posted_client_invoices())
            ):
                foreign_recv = self.filtered(
                    lambda l: l.line_type == "receivable"
                    and l.move_id
                    and l.id != line.id
                )
                if foreign_recv:
                    _warn(_(
                        "Esta factura proveedor no está ligada a los cobros "
                        "de esta acción. Cuidado: podrías estar usando "
                        "dinero de otro pago."
                    ), foreign_recv.mapped("move_id"), self.env["purchase.order"])
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for text in warnings:
            if text not in seen:
                seen.add(text)
                unique.append(text)
        return unique

    def _cf_postpone_remainder_amount(self):
        """Unpaid amount still to move when the line is only partially executed."""
        self.ensure_one()
        executed = sum(self.bank_allocation_ids.filtered(
            lambda alloc: alloc.state == "ejecutado"
        ).mapped("amount"))
        remainder = (self.amount or 0.0) - executed
        if self.currency_id:
            remainder = self.currency_id.round(remainder)
        return remainder

    def _cf_next_week_range(self):
        """First and last day of the week after the one of this line."""
        self.ensure_one()
        if self.week_id and self.week_id.date_end:
            start = self.week_id.date_end + timedelta(days=1)
        else:
            start = self.plan_id._week_monday(self.date) + timedelta(days=7)
        return start, start + timedelta(days=6)

    def action_open_postpone_wizard(self):
        """Ask for the replacement payment date and scheduled date (next week)."""
        lines = self.filtered(
            lambda line: not line.is_omitted
            and line.state in ("draft", "pending", "parcialmente_ejecutado")
        )
        if not lines:
            return
        if len({line._cf_next_week_range() for line in lines}) > 1:
            raise UserError(_(
                "Las líneas a posponer tienen que ser de la misma semana."
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("Posponer"),
            "res_model": "cf.payment.plan.postpone.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_line_ids": lines.ids},
        }

    def action_set_postponed(self):
        """Postpone draft/pending fully, or only the unpaid remainder if partial.

        The replacement dates come from the postpone window through the
        context (cf_postpone_date, cf_postpone_scheduled_date). Without them,
        the payment date moves seven days.

        On parcialmente_ejecutado the existing subpayments stay on this line.
        Only a pending copy for the unpaid remainder is created next week.
        """
        for line in self:
            if line.is_omitted:
                continue
            if line.state == "parcialmente_ejecutado":
                postpone_amount = line._cf_postpone_remainder_amount()
                rounding = line.currency_id.rounding or 0.01
                if float_compare(postpone_amount, 0.0, precision_rounding=rounding) <= 0:
                    raise UserError(_(
                        "No queda monto por posponer en la línea %s."
                    ) % line._cf_line_chatter_label())
            elif line.state in ("draft", "pending"):
                postpone_amount = line.amount
            else:
                continue
            next_date = self.env.context.get("cf_postpone_date") or (
                line.date + timedelta(days=7)
            )
            next_scheduled = self.env.context.get("cf_postpone_scheduled_date")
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
                "amount": postpone_amount,
                "line_type": line.line_type,
                "move_id": line.move_id.id if line.move_id else False,
                "name": line.name,
                "state": "pending",
                "is_collected": line.is_collected if line.line_type == "receivable" else False,
                "bank_account_id": line.bank_account_id.id if line.bank_account_id else False,
                "registration_type": line.registration_type,
                "date_max": line.date_max,
            }
            if next_scheduled:
                copy_vals["scheduled_payment_date"] = next_scheduled
            next_date_max = self.env.context.get("cf_postpone_date_max")
            if line.line_type != "receivable":
                # Wizard passes an explicit max; AI postpone only moves date +7 and
                # would keep an old date_max that is earlier than the new payment date.
                # Bridge postpone can inherit cf_postpone_date_max from a cartera
                # wizard call — always clamp so date_max is never before date.
                if next_date_max:
                    copy_vals["date_max"] = next_date_max
                if not copy_vals.get("date_max") or copy_vals["date_max"] < next_date:
                    copy_vals["date_max"] = next_date
            line.env["cf.payment.plan.line"].with_context(
                cf_payment_plan_auto_line=True,
            ).create(copy_vals)
            open_allocs = line.bank_allocation_ids.filtered(
                lambda alloc: alloc.state not in ("ejecutado", "devuelto", "pospuesto")
            )
            if open_allocs:
                open_allocs.with_context(
                    cf_from_line_postpone=True,
                    cf_skip_parent_sync=True,
                ).write({"state": "pospuesto"})
            # Subpayments stay on the original line; open ones become pospuesto.
            line.with_context(cf_skip_line_week_log=True).write({"state": "postponed"})
            if line.bank_allocation_ids:
                line._cf_log_line_event(_(
                    "El usuario %(user)s pospuso el restante (%(amount)s) de %(line)s "
                    "a %(date)s. Los subpagos ejecutados y devueltos se conservaron; "
                    "los demás pasaron a pospuesto."
                ) % {
                    "user": self.env.user.display_name,
                    "amount": postpone_amount,
                    "line": line._cf_line_chatter_label(),
                    "date": next_date,
                })
            else:
                line._cf_log_line_event(_(
                    "User %(user)s postponed line %(line)s to %(date)s."
                ) % {
                    "user": self.env.user.display_name,
                    "line": line._cf_line_chatter_label(),
                    "date": next_date,
                })
            if line.line_type == "receivable" and line.move_id:
                replacement = line.plan_id.line_ids.filtered(
                    lambda item: item.move_id == line.move_id
                    and item.line_type == "receivable"
                    and not item.is_omitted
                    and item.state == "pending"
                    and item.id != line.id
                ).sorted("id")[-1:]
                (replacement or line)._cf_sync_vendor_schedule_from_client_bridge(
                    reason=_("posponer factura cliente")
                )

    def _cf_reschedule_to_date(self, target_date, reason=None):
        """Move open lines to target_date and keep week/date_max consistent.

        Used when PO client invoices change: can move earlier or later (unlike
        postpone, which only creates a later replacement).
        """
        if not target_date:
            return self.browse()
        moved = self.browse()
        reason = reason or _(
            "reprogramación por vínculo orden de compra / factura cliente"
        )
        for line in self:
            if line.is_omitted:
                continue
            if line.state not in (
                "draft", "pending", "planeado", "parcialmente_ejecutado"
            ):
                continue
            plan = line.plan_id
            if not plan:
                continue
            if plan._line_touches_complete_week(line):
                # A closed week keeps its own lines. A later client date
                # still moves the payment out to that open week.
                line_monday = (
                    line.week_id.date_start
                    if line.week_id and line.week_id.date_start
                    else plan._week_monday(line.date)
                )
                if line_monday and plan._week_monday(target_date) == line_monday:
                    continue
            effective = fields.Date.to_date(target_date)
            # Do not schedule before the plan starts.
            if plan.date_start and effective < plan.date_start:
                effective = plan.date_start
            # Never clamp down to plan.date_end: client+7 must win
            # (e.g. client 30-dic → vendor 6-ene). Extend the plan instead.
            plan._cf_ensure_plan_covers_date(effective)
            effective = plan._resolve_line_date_for_generation(effective)
            if not effective:
                line._cf_log_line_event(_(
                    "No se pudo reprogramar %(line)s a %(target)s: no hay semana "
                    "abierta dentro del plan (%(start)s – %(end)s)."
                ) % {
                    "line": line._cf_line_chatter_label(),
                    "target": target_date,
                    "start": plan.date_start or _("sin inicio"),
                    "end": plan.date_end or _("sin fin"),
                })
                continue
            if (
                line.date == effective
                and (line.scheduled_payment_date or effective) == effective
            ):
                continue
            old_date = line.date
            write_vals = {
                "date": effective,
                "scheduled_payment_date": effective,
            }
            if line.date_max and line.date_max < effective:
                write_vals["date_max"] = effective
            monday = plan._get_next_open_week_monday(effective)
            if monday:
                sunday = monday + timedelta(days=6)
                week = plan.week_ids.filtered(lambda w: w.date_start == monday)[:1]
                if not week:
                    week = self.env["cf.payment.plan.week"].create({
                        "plan_id": plan.id,
                        "date_start": monday,
                        "date_end": sunday,
                    })
                write_vals["week_id"] = week.id
                if effective < monday or effective > sunday:
                    write_vals["date"] = monday
                    write_vals["scheduled_payment_date"] = monday
            line.with_context(
                cf_skip_line_week_log=True,
                cf_from_client_vendor_bridge=True,
            ).write(write_vals)
            line._cf_log_line_event(_(
                "El usuario %(user)s reprogramó %(line)s por %(reason)s: "
                "%(old)s → %(new)s."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
                "reason": reason,
                "old": old_date or _("sin fecha"),
                "new": effective,
            })
            moved |= line
        return moved

    def _cf_vendor_bill_bridge_date(self, bill):
        """Latest client-based payment date for a vendor bill, or False."""
        if not bill:
            return False
        orders = self.env["purchase.order"].search([
            ("invoice_ids", "in", bill.ids),
            ("state", "!=", "cancel"),
        ])
        dates = []
        for order in orders:
            if not order._cf_posted_client_invoices():
                continue
            target = self._cf_client_bridge_vendor_target_date(order)
            if target:
                dates.append(target)
        return max(dates) if dates else False

    def _cf_client_bridge_vendor_target_date(self, order, extra_dates=None):
        """Latest vendor target: client formula and (receivable plan date + 7 days).

        Formula already includes +7. Plan/postpone dates are collection dates, so
        the same +7 buffer is applied before comparing with the vendor line.
        """
        PurchaseOrder = self.env["purchase.order"]
        dates = []
        clients = order.cf_client_invoice_ids.filtered(
            lambda move: move.state == "posted" and move.move_type == "out_invoice"
        )
        formula = PurchaseOrder._cf_vendor_bill_target_date_from_clients(clients)
        if formula:
            dates.append(formula)
        for invoice in clients:
            recv_lines = self.env["cf.payment.plan.line"].search([
                ("move_id", "=", invoice.id),
                ("line_type", "=", "receivable"),
                ("is_omitted", "=", False),
                ("state", "in", (
                    "draft", "pending", "planeado", "parcialmente_ejecutado"
                )),
            ])
            for recv in recv_lines:
                plan_date = recv.scheduled_payment_date or recv.date
                if plan_date:
                    dates.append(plan_date + timedelta(days=7))
        for value in extra_dates or []:
            if value:
                dates.append(value + timedelta(days=7))
        return max(dates) if dates else False

    def _cf_sync_vendor_schedule_from_client_bridge(self, reason=None):
        """If this receivable is listed on a PO, maybe postpone linked vendor lines.

        Target date = max(invoice_date + payment terms + 7 among clients,
        open receivable plan dates + 7). When the target is later than the vendor
        line date, postpone that vendor line. Logs who did it.
        """
        if self.env.context.get("cf_from_client_vendor_bridge"):
            return
        PurchaseOrder = self.env["purchase.order"]
        reason = reason or _("cambio de fecha de factura cliente")
        for client_line in self.filtered(
            lambda line: line.line_type == "receivable"
            and line.move_id
            and line.move_id.state == "posted"
            and line.move_id.move_type == "out_invoice"
        ):
            orders = PurchaseOrder.search([
                ("cf_client_invoice_ids", "in", client_line.move_id.ids),
                ("state", "!=", "cancel"),
            ])
            for order in orders:
                extra = [client_line.scheduled_payment_date or client_line.date]
                target_date = client_line._cf_client_bridge_vendor_target_date(
                    order, extra_dates=extra
                )
                if not target_date:
                    continue
                for bill in order._cf_linked_vendor_bills():
                    vendor_lines = self.env["cf.payment.plan.line"].search([
                        ("move_id", "=", bill.id),
                        ("line_type", "=", "invoice"),
                        ("is_omitted", "=", False),
                        ("state", "in", (
                            "draft", "pending", "planeado", "parcialmente_ejecutado"
                        )),
                    ])
                    for vendor_line in vendor_lines:
                        if not vendor_line.date or vendor_line.date >= target_date:
                            continue
                        old_date = vendor_line.date
                        vendor_date_max = max(
                            filter(None, [
                                vendor_line.date_max,
                                target_date,
                            ])
                        )
                        vendor_line.with_context(
                            cf_postpone_date=target_date,
                            cf_postpone_scheduled_date=target_date,
                            cf_postpone_date_max=vendor_date_max,
                            cf_from_client_vendor_bridge=True,
                        ).action_set_postponed()
                        vendor_line._cf_log_line_event(_(
                            "%(user)s pospuso %(line)s por %(reason)s: "
                            "%(old)s → %(new)s (orden %(order)s / factura "
                            "cliente %(client)s)."
                        ) % {
                            "user": self.env.user.display_name,
                            "line": vendor_line._cf_line_chatter_label(),
                            "reason": reason,
                            "old": old_date,
                            "new": target_date,
                            "order": order.name or order.display_name,
                            "client": (
                                client_line.move_id.name
                                or client_line.move_id.display_name
                            ),
                        })

    def action_set_cancelled(self):
        for line in self:
            if line.is_omitted or line.state not in ("draft", "pending"):
                continue
            line.with_context(cf_skip_line_week_log=True).write({"state": "cancelled"})
            line._cf_log_line_event(_(
                "User %(user)s cancelled line %(line)s."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
            })

    def action_set_processed_manually(self):
        """Marca la línea como procesada fuera del plan (no vuelve a proyectarse en borrador)."""
        for line in self:
            if line.is_omitted or line.state not in ("draft", "pending"):
                continue
            line.with_context(cf_skip_line_week_log=True).write({
                "state": "processed_manually",
                "preplan": False,
            })
            line._cf_log_line_event(_(
                "User %(user)s marked line %(line)s as processed manually."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
            })

    def action_set_paid_previously(self):
        """Marca la línea como ya pagada y quita proyecciones de la misma cuota (semana siguiente)."""
        for line in self:
            if line.is_omitted or line.state not in (
                "draft", "pending", "cancelled", "processed_manually", "postponed"
            ):
                continue
            vals = {"state": "paid_previously"}
            if line.line_type == "receivable":
                vals["is_collected"] = True
            line.with_context(cf_skip_line_week_log=True).write(vals)
            line._cf_log_line_event(_(
                "User %(user)s marked line %(line)s as already paid previously."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
            })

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
        successor_amount = self.amount
        if self.bank_allocation_ids.filtered(lambda alloc: alloc.state == "ejecutado"):
            successor_amount = self._cf_postpone_remainder_amount()
        domain = [
            ("plan_id", "=", self.plan_id.id),
            ("id", "!=", self.id),
            ("state", "=", "pending"),
            ("date", "=", next_date),
            ("line_type", "=", self.line_type),
            ("amount", "=", successor_amount),
            ("configuration_id", "=", self.configuration_id.id if self.configuration_id else False),
            ("partner_id", "=", self.partner_id.id if self.partner_id else False),
            ("move_id", "=", self.move_id.id if self.move_id else False),
            ("is_omitted", "=", False),
        ]
        Line = self.env["cf.payment.plan.line"]
        if next_week:
            found = Line.search(domain + [("week_id", "=", next_week.id)], limit=1)
            if found:
                return found
        return Line.search(domain, limit=1)

    def action_omit_line(self):
        """Open wizard to omit selected lines with a required reason."""
        lines = self.filtered(lambda l: not l.is_omitted)
        if not lines:
            raise UserError(_("The selected lines are already omitted."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Omit lines"),
            "res_model": "cf.payment.plan.line.omit.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_line_ids": [(6, 0, lines.ids)],
            },
        }

    def action_restore_omitted_line(self):
        """Return omitted lines to cartera or payment pages.

        If generation created a replacement while this line was omitted, that
        active duplicate is omitted so the restored record is unique.
        """
        lines = self.filtered("is_omitted")
        if not lines:
            raise UserError(_("The selected lines are not omitted."))
        for line in lines:
            duplicates = line._cf_find_active_duplicates()
            if duplicates:
                duplicates.with_context(
                    cf_omit_reason=_(
                        "Omitted automatically because the original line was restored."
                    ),
                    cf_omit_source="procedure",
                ).unlink()
        lines.with_context(cf_allow_omit_write=True).write({
            "is_omitted": False,
            "omit_reason": False,
            "omit_source": False,
            "omit_date": False,
            "omitted_by_id": False,
        })
        for line in lines:
            dest = _("Cartera") if line.line_type == "receivable" else _("Payment lines")
            line._cf_log_line_event(_(
                "User %(user)s restored line %(line)s to %(dest)s."
            ) % {
                "user": self.env.user.display_name,
                "line": line._cf_line_chatter_label(),
                "dest": dest,
            })
        active_model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")
        if active_model in ("cf.payment.plan", "cf.payment.plan.week") and active_id:
            return {
                "type": "ir.actions.act_window",
                "res_model": active_model,
                "res_id": active_id,
                "view_mode": "form",
                "target": "current",
            }
        return True

    def _cf_find_active_duplicates(self):
        """Active (not omitted) lines in the same plan that represent the same obligation."""
        self.ensure_one()
        if not self.plan_id:
            return self.env["cf.payment.plan.line"]
        domain = [
            ("plan_id", "=", self.plan_id.id),
            ("id", "!=", self.id),
            ("is_omitted", "=", False),
            ("line_type", "=", self.line_type),
        ]
        if self.move_id:
            domain.append(("move_id", "=", self.move_id.id))
            return self.search(domain)
        if self.configuration_id:
            domain.extend([
                ("configuration_id", "=", self.configuration_id.id),
                ("date", "=", self.date),
                ("partner_id", "=", self.partner_id.id if self.partner_id else False),
                ("name", "=", self.name),
            ])
            return self.search(domain)
        domain.extend([
            ("date", "=", self.date),
            ("amount", "=", self.amount),
            ("partner_id", "=", self.partner_id.id if self.partner_id else False),
            ("name", "=", self.name),
            ("configuration_id", "=", False),
            ("move_id", "=", False),
        ])
        return self.search(domain)

    def _cf_active_subpayments(self):
        """Subpayments that still count (returned ones stay as history)."""
        self.ensure_one()
        return self.bank_allocation_ids.filtered(
            lambda alloc: alloc.state != "devuelto"
        )

    def _cf_executed_subpayments(self):
        self.ensure_one()
        return self.bank_allocation_ids.filtered(
            lambda alloc: alloc.state == "ejecutado"
        )

    def _cf_needs_reset_draft_confirm(self):
        """True when there is exactly one active subpayment and it is executed."""
        self.ensure_one()
        active = self._cf_active_subpayments()
        executed = self._cf_executed_subpayments()
        if not executed:
            return False
        return len(active) == 1 and active.state == "ejecutado"

    def _cf_blocks_full_reset_to_draft(self):
        """True when executed subpayments exist and there is more than one active."""
        self.ensure_one()
        if not self._cf_executed_subpayments():
            return False
        return len(self._cf_active_subpayments()) > 1

    def action_reset_line_to_draft(self):
        """Allow reverting to draft only with special permission (group).

        If there are executed subpayments:
        - one subpayment for the line → confirm wizard, then reset
        - several subpayments → cannot bulk reset; use Devuelto por el banco
          on the matching subpayment in Ver subpagos
        Without executed subpayments, resets as before.
        """
        if not self.env.user.has_group("cf_cash_flow.group_cf_cash_flow_line_revert"):
            raise UserError(
                _("You do not have permission to revert plan lines to draft.")
            )
        if self.filtered(lambda line: line.state == "postponed" and not line.is_omitted):
            raise UserError(_("Un pago pospuesto no se puede pasar a borrador."))

        if not self.env.context.get("cf_reset_draft_confirmed"):
            blocked = self.filtered(
                lambda line: not line.is_omitted and line._cf_blocks_full_reset_to_draft()
            )
            if blocked:
                raise UserError(_(
                    "Esta línea tiene varios subpagos y hay pagos ejecutados. "
                    "No se puede devolver todo a borrador de una vez. "
                    "Abra Ver subpagos y use Devuelto por el banco en el "
                    "subpago que corresponda."
                ))
            need_confirm = self.filtered(
                lambda line: not line.is_omitted and line._cf_needs_reset_draft_confirm()
            )
            if need_confirm:
                # Incluye también las demás líneas seleccionadas sin
                # subpagos ejecutados, para no perderlas al confirmar.
                to_reset = self.filtered(lambda line: not line.is_omitted)
                wizard = self.env["cf.payment.plan.line.reset.draft.wizard"].create({
                    "warning_text": _(
                        "Vas a devolver este pago a borrador. El subpago "
                        "ejecutado también volverá a borrador. ¿Confirmas?"
                    ),
                    "line_ids": [(6, 0, to_reset.ids)],
                })
                return {
                    "type": "ir.actions.act_window",
                    "name": _("Volver a borrador"),
                    "res_model": "cf.payment.plan.line.reset.draft.wizard",
                    "res_id": wizard.id,
                    "view_mode": "form",
                    "target": "new",
                    "views": [[False, "form"]],
                }
        return self._cf_reset_lines_to_draft()

    def _cf_reset_lines_to_draft(self):
        """Apply the draft reset on the selected lines (after checks/wizard)."""
        weeks_to_reopen = self.env["cf.payment.plan.week"]
        for line in self:
            if line.is_omitted:
                continue
            if line.state not in (
                "pending",
                "planeado",
                "parcialmente_ejecutado",
                "executed",
                "cancelled",
                "processed_manually",
                "paid_previously",
            ):
                continue
            executed = line._cf_executed_subpayments()
            line.with_context(
                cf_skip_line_week_log=True,
                cf_from_executed_button=True,
            ).write({"state": "draft", "is_collected": False})
            if executed:
                line._cf_log_line_event(_(
                    "%(user)s devolvió %(line)s a borrador (confirmó el "
                    "aviso). El subpago ejecutado también quedó en borrador."
                ) % {
                    "user": self.env.user.display_name,
                    "line": line._cf_line_chatter_label(),
                })
            else:
                line._cf_log_line_event(_(
                    "%(user)s devolvió %(line)s a borrador."
                ) % {
                    "user": self.env.user.display_name,
                    "line": line._cf_line_chatter_label(),
                })
            if line.week_id and line.week_id.state == "complete":
                weeks_to_reopen |= line.week_id
        if weeks_to_reopen:
            weeks_to_reopen.with_context(cf_from_line_revert_to_draft=True).sudo().write(
                {"state": "in_progress"}
            )
        return True
