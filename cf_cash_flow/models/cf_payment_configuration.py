# -*- coding: utf-8 -*-
import logging
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# Months of the year for start month selection (applies according to recurrence)
MONTH_SELECTION = [
    ("1", "January"),
    ("2", "February"),
    ("3", "March"),
    ("4", "April"),
    ("5", "May"),
    ("6", "June"),
    ("7", "July"),
    ("8", "August"),
    ("9", "September"),
    ("10", "October"),
    ("11", "November"),
    ("12", "December"),
]

class CfPaymentConfiguration(models.Model):
    """Unified payment rule for cash flow (type, recurrence, amount, dates, payroll rules)."""

    _name = "cf.payment.configuration"
    _description = "Cash Flow Payment Configuration"
    _order = "sequence, name, partner_id, id"

    # --- From former concept (type and projection behaviour) ---
    name = fields.Char(
        string="Description",
        required=True,
        help="Readable description of the payment rule.",
    )
    code = fields.Char(
        string="Code",
        help="Internal code to identify the rule.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Controls the display order.",
    )
    description = fields.Text(
        string="Notes",
    )
    expense_type_id = fields.Many2one(
        comodel_name="cf.expense.type",
        string="Expense Type",
        required=True,
        default=lambda self: self.env.ref(
            "cf_cash_flow.expense_type_other",
            raise_if_not_found=False,
        ),
    )
    use_fixed_amount = fields.Boolean(
        string="Use fixed projected amount",
        default=True,
        help="If set, this rule will use a fixed amount (or payroll average) for the projection.",
    )
    use_vendor_bills = fields.Boolean(
        string="Include vendor bills",
        default=False,
        help="If set, the payment plan will look for vendor bills for this rule (partner filter applies).",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner / Beneficiary",
        help="For rules linked to a specific partner (bank, supplier, etc.).",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    recurrence_type = fields.Selection(
        selection=[
            ("once", "Once"),
            ("monthly", "Monthly"),
            ("bimonthly", "Bimonthly"),
            ("quarterly", "Quarterly"),
            ("quatrimestral", "Quatrimestral (4 months)"),
            ("semiannual", "Semiannual"),
            ("annual", "Annual"),
        ],
        string="Recurrence",
        default="monthly",
        required=True,
    )
    day_of_month = fields.Integer(
        string="Day of month",
        default=1,
        help="Payment day for monthly/bimonthly/etc. recurrences. "
             "If the month has fewer days, the last day of the month is used.",
    )
    amount = fields.Monetary(
        string="Fixed projected amount",
        help="Amount to use in payment plan projections (when not using payroll average).",
    )
    start_date = fields.Date(
        string="Start date",
        help="Date from which the rule is valid.",
    )
    end_date = fields.Date(
        string="End date",
        help="Date until which the rule is valid.",
    )
    month = fields.Selection(
        selection=MONTH_SELECTION,
        string="Month",
        help="Starting month for the configuration; applicable months depend on recurrence type.",
    )
    use_accounts = fields.Boolean(
        string="Use Accounts",
        default=False,
        help="If set, restrict this configuration to the selected accounting accounts.",
    )
    account_ids = fields.Many2many(
        comodel_name="account.account",
        relation="cf_payment_configuration_account_rel",
        column1="configuration_id",
        column2="account_id",
        string="Accounts",
        copy=True,
        help="Accounting accounts to use when 'Use Accounts' is enabled.",
    )
    account_deduction_ids = fields.Many2many(
        comodel_name="account.account",
        relation="cf_payment_configuration_account_deduct_rel",
        column1="configuration_id",
        column2="account_id",
        string="Deduction accounts",
        copy=True,
        help="Posted move lines on these accounts (credit sum, same period as base accounts) are subtracted from the projected amount, similar to excluded salary rules.",
    )
    payroll_advanced = fields.Boolean(
        string="Advanced Payroll Configuration",
        default=False,
        help="Enable advanced payroll rules (include/exclude salary rules).",
    )
    rules_includes_ids = fields.Many2many(
        comodel_name="hr.salary.rule",
        relation="cf_payment_config_rules_include_rel",
        column1="configuration_id",
        column2="salary_rule_id",
        string="Rules Include",
        help="Salary rules to include when advanced payroll configuration is enabled.",
    )
    rules_excludes_ids = fields.Many2many(
        comodel_name="hr.salary.rule",
        relation="cf_payment_config_rules_exclude_rel",
        column1="configuration_id",
        column2="salary_rule_id",
        string="Rules Exclude",
        help="Salary rules to exclude when advanced payroll configuration is enabled.",
    )
    use_salary_percentages = fields.Boolean(
        string="Salary percentages",
        default=False,
        help="If enabled, amounts will be projected based on a percentage of salary "
             "over active contracts according to configured rules.",
    )
    salary_percentage_rule_ids = fields.One2many(
        comodel_name="cf.salary.percentage.rule",
        inverse_name="configuration_id",
        string="Percentage rules",
        copy=True,
    )
    project_last_calculation = fields.Boolean(
        string="Project last calculation",
        default=False,
        help="If set, the amount calculated for the first period (e.g. payroll average, "
             "salary percentage, or accounts sum) will be reused for all following periods "
             "in the plan (monthly, bimonthly, quarterly, etc.).",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
    )

    _sql_constraints = [
        (
            "cf_payment_configuration_code_company_uniq",
            "unique(code, company_id)",
            _("The rule code must be unique per company."),
        )
    ]

    @api.constrains("use_accounts", "payroll_advanced", "use_salary_percentages")
    def _check_mutual_exclusive_config(self):
        for config in self:
            active_count = sum([
                config.use_accounts,
                config.payroll_advanced,
                config.use_salary_percentages,
            ])
            if active_count > 1:
                raise ValidationError(
                    _("Only one of 'Use Accounts', 'Advanced Payroll Configuration' "
                      "or 'Salary percentages' can be enabled at a time.")
                )

    @api.constrains("account_ids", "account_deduction_ids")
    def _check_accounts_no_overlap_deductions(self):
        for config in self:
            if not config.account_ids or not config.account_deduction_ids:
                continue
            overlap = set(config.account_ids.ids) & set(config.account_deduction_ids.ids)
            if overlap:
                raise ValidationError(
                    _("An account cannot appear in both 'Accounts' and 'Deduction accounts'.")
                )

    @api.constrains("recurrence_type", "use_accounts", "month")
    def _check_annual_use_accounts_month(self):
        for config in self:
            if (
                config.recurrence_type == "annual"
                and config.use_accounts
                and not config.month
            ):
                raise ValidationError(
                    _(
                        "For annual recurrence with 'Use Accounts', the Month field is required "
                        "to determine the payment date (day comes from 'Day of month')."
                    )
                )

    @api.onchange("use_accounts", "payroll_advanced", "use_salary_percentages")
    def _onchange_mutual_exclusive_config(self):
        """Solo uno de use_accounts, payroll_advanced o use_salary_percentages puede estar activo."""
        if self.use_accounts:
            self.payroll_advanced = False
            self.use_salary_percentages = False
        elif self.payroll_advanced:
            self.use_accounts = False
            self.use_salary_percentages = False
        elif self.use_salary_percentages:
            self.use_accounts = False
            self.payroll_advanced = False

    @api.onchange("expense_type_id", "partner_id")
    def _onchange_expense_partner(self):
        if not self.name and (self.expense_type_id or self.partner_id):
            base = self.expense_type_id.name if self.expense_type_id else _("Payment")
            if self.partner_id:
                self.name = "%s - %s" % (base, self.partner_id.name)
            else:
                self.name = base

    def _is_valid_for_range(self, date_start, date_end):
        """Check if this configuration applies to the given date range."""
        self.ensure_one()
        if not self.active:
            return False
        if self.start_date and self.start_date > date_end:
            return False
        if self.end_date and self.end_date < date_start:
            return False
        return True

    def _iter_projected_dates(self, date_start, date_end):
        """Yield projected payment dates within the range.
        Respects config start_date and end_date: only yields dates within
        [max(date_start, start_date), min(date_end, end_date)] when set.
        """
        self.ensure_one()
        if not self._is_valid_for_range(date_start, date_end):
            return

        # Rango efectivo: intersección del plan con la vigencia de la configuración
        effective_start = (
            max(date_start, self.start_date) if self.start_date else date_start
        )
        effective_end = (
            min(date_end, self.end_date) if self.end_date else date_end
        )

        if self.recurrence_type == "once":
            ref_date = self.start_date or date_start
            if effective_start <= ref_date <= effective_end:
                yield ref_date
            return

        step_months = {
            "monthly": 1,
            "bimonthly": 2,
            "quarterly": 3,
            "quatrimestral": 4,
            "semiannual": 6,
            "annual": 12,
        }.get(self.recurrence_type, 1)

        # Quatrimestral: May→Jan-Apr, Sep→May-Aug, Jan→Sep-Dec(prev year)
        if self.recurrence_type == "quatrimestral":
            seen = set()
            for year in range(effective_start.year, effective_end.year + 2):
                for m in (5, 9, 1):
                    pay_year = year if m in (5, 9) else year + 1
                    payment_date = self._compute_day_in_month(pay_year, m)
                    if (
                        effective_start <= payment_date <= effective_end
                        and payment_date not in seen
                    ):
                        seen.add(payment_date)
                        yield payment_date
            return

        # Annual: use config.month (required for annual); one date per year in range
        if self.recurrence_type == "annual":
            month_num = int(self.month) if self.month else effective_start.month
            for year in range(effective_start.year, effective_end.year + 1):
                payment_date = self._compute_day_in_month(year, month_num)
                if effective_start <= payment_date <= effective_end:
                    yield payment_date
            return

        current = effective_start.replace(day=1)
        while current <= effective_end:
            payment_date = self._compute_day_in_month(current.year, current.month)
            if effective_start <= payment_date <= effective_end:
                yield payment_date
            current += relativedelta(months=step_months)

    def _compute_day_in_month(self, year, month):
        """Return a date with the configured day in the given month."""
        self.ensure_one()
        day = self.day_of_month or 1
        last_day = (date(year, month, 1) + relativedelta(months=1) -
                    relativedelta(days=1)).day
        if day > last_day:
            day = last_day
        return date(year, month, day)

    @api.model
    def create(self, vals):
        record = super().create(vals)
        _logger.info(
            "Created CF payment rule '%s' (ID %s, company %s)",
            record.name,
            record.id,
            record.company_id.id,
        )
        return record
