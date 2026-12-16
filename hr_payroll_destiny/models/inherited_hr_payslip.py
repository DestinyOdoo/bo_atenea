from dateutil.relativedelta import relativedelta
import pytz
from pytz import timezone
from datetime import datetime, time
import calendar
from odoo import api, models, fields, _
from odoo.exceptions import ValidationError
from collections import defaultdict
from odoo.tools import float_round
from calendar import monthrange
import logging

_logger = logging.getLogger(__name__)


class HrPayslip(models.Model):
    """Overwrite the hr payslip."""

    _inherit = "hr.payslip"

    eps_id = fields.Many2one("res.partner", "EPS")
    pension_fund_id = fields.Many2one("res.partner", "Pension Fund")
    unemployment_fund_id = fields.Many2one("res.partner", "Unemployment Fund")
    arl_id = fields.Many2one("res.partner", "ARL")
    prepaid_medicine_id = fields.Many2one("res.partner", "Prepaid Medicine")
    prepaid_medicine2_id = fields.Many2one("res.partner", "Prepaid Medicine 2")
    afc_id = fields.Many2one("res.partner", "AFC")
    voluntary_contribution_id = fields.Many2one("res.partner", "Voluntary Contribution")
    bank_account_id = fields.Many2one(
        "res.partner.bank", "Bank Account Number", help="Employee bank salary account"
    )
    unjustified = fields.Boolean(readonly=True)
    transfer_employee = fields.Boolean(readonly=True, copy=False)
    contract_completion = fields.Boolean("Contract Completion?")
    compensation_company_id = fields.Many2one(
        "res.company",
        "Compensation Company",
        default=lambda self: self.env.user.company_id,
    )
    voluntary_contribution2_id = fields.Many2one(
        "res.partner", "Voluntary Contribution2"
    )

    def unlink(self):
        res = True
        for s_id in self:
            s_id.ps_input_rf_ids.unlink()
            s_id.ps_input_no_rf_ids.unlink()
            s_id.ps_deductions_ids.unlink()
            s_id.ps_renting_additional_ids.unlink()
            s_id.ps_exempt_income_ids.unlink()
            res = super(HrPayslip, s_id).unlink()
        return res

    # this is override method for resolve the issues if any affect in another side then remove
    @api.model
    def _get_line_values(self, code_list, vals_list=None, compute_sum=False):
        if vals_list is None:
            vals_list = ["total"]
        valid_values = {"quantity", "amount", "total"}
        if set(vals_list) - valid_values:
            raise UserError(
                _(
                    "The following values are not valid:\n%s",
                    "\n".join(list(set(vals_list) - valid_values)),
                )
            )
        result = defaultdict(lambda: defaultdict(lambda: dict.fromkeys(vals_list, 0)))
        if not self or not code_list:
            return result
        self.env.flush_all()
        selected_fields = ",".join(
            "SUM(pl.%s) AS %s" % (vals, vals) for vals in vals_list
        )
        query = """
            SELECT
                p.id,
                pl.code,
                %s
            FROM hr_payslip_line pl
            JOIN hr_payslip p
            ON p.id = pl.slip_id
            WHERE p.id IN %s
            AND pl.code IN %s
            GROUP BY p.id, pl.code
        """ % (
            selected_fields,
            "%s",
            "%s",
        )
        self.env.cr.execute(query, (tuple(self.ids), tuple(code_list)))
        request_rows = self.env.cr.dictfetchall()
        for row in request_rows:
            code = row["code"]
            payslip_id = row["id"]
            for vals in vals_list:
                if compute_sum:
                    result[code]["sum"][vals] += row[vals] or 0
                result[code][payslip_id][vals] += row[vals] or 0
        return result

    @api.onchange("employee_id", "date_from", "date_to")
    def onchange_employee(self):
        if not self.employee_id or not self.date_from or not self.date_to:
            return
        original_date_from = self.date_from
        original_date_to = self.date_to

        # Fetch the latest contract for the employee
        contract = self.env["hr.contract"].search(
            [
                ("employee_id", "=", self.employee_id.id),
                ("state", "=", "open"),
                "|",
                ("date_end", "=", False),
                ("date_end", ">=", self.date_from),
            ],
            order="date_start desc",
            limit=1,
        )

        # Assign contract to the record
        # self.contract_id = contract
        # Ensure contract and struct_id are properly assigned
        # self.struct_id = contract.struct_id.id if contract.struct_id else False

        # Adjust date_from and date_to based on contract
        if (
            contract
            and contract.date_start
            and contract.date_start.month == original_date_from.month
            and contract.date_start.year == original_date_from.year
        ):
            self.date_from = contract.date_start
        if (
            contract
            and contract.date_end
            and contract.date_end.month == original_date_to.month
            and contract.date_end.year == original_date_to.year
        ):
            self.date_to = contract.date_end
        else:
            self.date_to = original_date_to

        # Update fields from the employee record
        self.eps_id = self.employee_id.eps_id.id or False
        self.pension_fund_id = self.employee_id.pension_fund_id.id or False
        self.unemployment_fund_id = self.employee_id.unemployment_fund_id.id or False
        self.arl_id = self.employee_id.arl_id.id or False
        self.prepaid_medicine_id = self.employee_id.prepaid_medicine_id.id or False
        self.afc_id = self.employee_id.afc_id.id or False
        self.voluntary_contribution_id = (
            self.employee_id.voluntary_contribution_id.id or False
        )
        self.voluntary_contribution2_id = (
            self.employee_id.voluntary_contribution2_id.id or False
        )
        self.bank_account_id = self.employee_id.bank_account_id.id or False

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
            ###
            pass

    def create(self, vals):
        if self._context.get("transfer_data", "") and not vals.get("employee_id", ""):
            return False
        employee_id = self.env["hr.employee"].browse(vals.get("employee_id"))
        vals.update(
            {
                "eps_id": employee_id.eps_id.id,
                "pension_fund_id": employee_id.pension_fund_id.id,
                "unemployment_fund_id": employee_id.unemployment_fund_id.id,
                "arl_id": employee_id.arl_id.id,
                "prepaid_medicine_id": employee_id.prepaid_medicine_id.id,
                "afc_id": employee_id.afc_id.id,
                "voluntary_contribution_id": employee_id.voluntary_contribution_id.id,
                "voluntary_contribution2_id": employee_id.voluntary_contribution2_id.id,
                "bank_account_id": employee_id.bank_account_id.id,
            }
        )
        return super(HrPayslip, self).create(vals)

    def action_update_entities(self):
        vals = {
            "eps_id": self.employee_id.eps_id.id,
            "pension_fund_id": self.employee_id.pension_fund_id.id,
            "unemployment_fund_id": self.employee_id.unemployment_fund_id.id,
            "arl_id": self.employee_id.arl_id.id,
            "prepaid_medicine_id": self.employee_id.prepaid_medicine_id.id,
            "afc_id": self.employee_id.afc_id.id,
            "voluntary_contribution_id": self.employee_id.voluntary_contribution_id.id,
            "voluntary_contribution2_id": self.employee_id.voluntary_contribution2_id.id,
        }
        self.write(vals)

    def _sort_by_sequence(self, lines):
        work_entry_type = self.env["hr.work.entry.type"]
        return sorted(
            lines,
            key=lambda d: work_entry_type.browse(d["work_entry_type_id"]).sequence,
        )
        
    def _is_first_day_of_month(self, d):
        """Checks if the date is the first day of the month."""
        return d.day == 1

    def _is_last_day_of_month(self, d):
        """Checks if the date is the last day of the month."""
        # Calculate the last day of the month for the given date 'd'
        # Go to the next month and subtract one day to get the last day of the current month
        next_month = d + relativedelta(months=1)
        return d.day == (next_month - relativedelta(days=1)).day

    def _is_settlement_only_payslip(self):
        """Liquidación posterior a la fecha de terminación de contrato."""
        self.ensure_one()
        completion = getattr(self, 'contract_completion_id', False)
        return bool(completion and self.date_from > completion.date)

    def compute_total_days(self):
        """
        Calculates the total number of days between date_from and date_to,
        applying the 30-day rule for full months.
        """
        total_days = 0
        for record in self:
            if record._is_settlement_only_payslip():
                return 0

            if not record.date_from or not record.date_to:
                continue

            if record.date_from > record.date_to:
                # Odoo's compute methods usually don't raise errors directly for UI reasons.
                # You might want to add a warning message instead or handle it upstream.
                return total_days
                continue

            total_days = 0
            current_date = record.date_from

            while current_date <= record.date_to:
                # Check if the current range covers full months where both dates are start/end of the month.
                if self._is_first_day_of_month(current_date) and self._is_last_day_of_month(record.date_to) and \
                   current_date.month <= record.date_to.month and current_date.year <= record.date_to.year and \
                   current_date.replace(day=record.date_to.day) == record.date_to:
                    
                    # If the range covers complete months where both dates are month start/end,
                    # and the start month is before or equal to the end month,
                    # each month is considered 30 days.
                    months_diff = (record.date_to.year - current_date.year) * 12 + (record.date_to.month - current_date.month) + 1
                    total_days += months_diff * 30
                    current_date = record.date_to + relativedelta(days=1) # Exit loop
                elif self._is_first_day_of_month(current_date) and self._is_last_day_of_month(current_date):
                    # If the current date itself represents a full month (first and last day of that month),
                    # add 30 days.
                    total_days += 30
                    current_date += relativedelta(months=1)
                else:
                    # For all other cases (partial months or individual days), simply add one day.
                    total_days += 1
                    current_date += relativedelta(days=1)
            return total_days

    def _get_worked_day_lines(self, domain=None, check_out_of_contract=True):
        self.ensure_one()
        if self._is_settlement_only_payslip():
            contract = self.contract_id
            hours_per_day = 8.0
            if contract and contract.resource_calendar_id:
                hours_per_day = contract.resource_calendar_id.hours_per_day or 8.0
            work_entry_type = self.env.ref(
                "hr_work_entry.work_entry_type_attendance"
            )
            return [{
                "name": _("Worked Days"),
                "code": "WORK100",
                "work_entry_type_id": work_entry_type.id,
                "sequence": 1,
                "number_of_days": 0,
                "number_of_hours": 0,
            }]

        contract = self.contract_id

        days_calculated = self.compute_total_days()

        # Fallback to empty if no contract or fix_days not enabled
        if (
            not contract
            or not contract.resource_calendar_id
            or not contract.resource_calendar_id.fix_days
        ):
            return []

        calendar = contract.resource_calendar_id
        hours_per_day = calendar.hours_per_day or 8.0

        # --- Initialize leave info ---
        leave_domain = [
            ("employee_id", "=", contract.employee_id.id),
            ("state", "not in", ("draft", "cancel", "refuse")),
            ("date_from", "<=", self.date_to),
            ("date_to", ">=", self.date_from),
        ]
        leaves = self.env["hr.leave"].search(leave_domain)

        total_leave_days = 0.0
        leave_lines = []
        added_codes = set()

        for leave in leaves:
            status = leave.holiday_status_id
            if status.no_count_in_payroll:
                continue

            if not status.is_sumar_en_nomina:                
                leave_start = max(leave.date_from.date(), self.date_from)
                leave_end = min(leave.date_to.date(), self.date_to)
                leave_days = (leave_end - leave_start).days + 1
                if leave.request_unit_half:
                    leave_days = 0.5

                total_leave_days += leave_days

                code = status.name or "LEAVE"
                if code not in added_codes:
                    leave_lines.append(
                        {
                            "name": status.name or _("Leave"),
                            "code": code,
                            "work_entry_type_id": status.work_entry_type_id.id
                            if status.work_entry_type_id
                            else self.env.ref(
                                "hr_work_entry_contract.work_entry_type_leave"
                            ).id,
                            "sequence": 5,
                            "number_of_days": leave_days,
                            "number_of_hours": leave_days * hours_per_day,
                        }
                    )
                    added_codes.add(code)
                else:
                    line = next(l for l in leave_lines if l["code"] == code)
                    line["number_of_days"] += leave_days
                    line["number_of_hours"] += leave_days * hours_per_day
            else:
                leave_start = max(leave.date_from.date(), self.date_from)
                leave_end = min(leave.date_to.date(), self.date_to)
                leave_days = leave.number_of_days
                if leave.request_unit_half:
                    leave_days = 0.5

                code = status.name or "LEAVE"
                if code not in added_codes:
                    leave_lines.append(
                        {
                            "name": status.name or _("Leave"),
                            "code": code,
                            "work_entry_type_id": status.work_entry_type_id.id
                            if status.work_entry_type_id
                            else self.env.ref(
                                "hr_work_entry_contract.work_entry_type_leave"
                            ).id,
                            "sequence": 5,
                            "number_of_days": leave_days,
                            "number_of_hours": leave_days * hours_per_day,
                        }
                    )
                    added_codes.add(code)
                else:
                    line = next(l for l in leave_lines if l["code"] == code)
                    line["number_of_days"] += leave_days
                    line["number_of_hours"] += leave_days * hours_per_day
        # --- Add fixed WORK100 line for 30-day month minus leaves ---
        if days_calculated > 30:
            days_calculated = 30
        worked_days = float_round(days_calculated - total_leave_days, precision_digits=2)
        work_entry_type = self.env.ref("hr_work_entry.work_entry_type_attendance")
        lines = [
            {
                "name": _("Worked Days"),
                "code": "WORK100",
                "work_entry_type_id": work_entry_type.id,
                "sequence": 1,
                "number_of_days": worked_days,
                "number_of_hours": float_round(worked_days * hours_per_day, 2),
            }
        ]

        # --- Append leave lines ---
        lines.extend(leave_lines)

        # --- Add extra hours (if any) ---
        extra_hours = getattr(self, "extra_hours", 0.0)
        if extra_hours > 0:
            extra_days = float_round(extra_hours / hours_per_day, 2)
            lines.append(
                {
                    "name": _("Extra Hours"),
                    "code": "EXTRA",
                    "work_entry_type_id": self.env.ref(
                        "hr_work_entry.work_entry_type_overtime"
                    ).id,
                    "sequence": 15,
                    "number_of_days": extra_days,
                    "number_of_hours": extra_hours,
                }
            )

        return self._sort_by_sequence(lines)

    @api.onchange("contract_id")
    def onchange_contract(self):
        if self.contract_id and self.contract_id.struct_id:
            self.journal_id = self.contract_id.struct_id.journal_id.id
        else:
            self.journal_id = False


class HrPayslipWorkedDays(models.Model):
    _inherit = "hr.payslip.worked_days"

    def create(self, vals):
        # Handle case where vals is a list of dictionaries
        if isinstance(vals, list):
            for val in vals:
                if self._context.get("transfer_data") and (
                    not val.get("payslip_id") or not val.get("contract_id")
                ):
                    return False
        # Handle case where vals is a single dictionary
        else:
            if self._context.get("transfer_data") and (
                not vals.get("payslip_id") or not vals.get("contract_id")
            ):
                return False

        # Proceed with the actual creation if validation passes
        return super(HrPayslipWorkedDays, self).create(vals)

    employee_id = fields.Many2one(
        "hr.employee", related="payslip_id.employee_id", store=1
    )
    description = fields.Text("Description Details")

    def write(self, vals):
        res = super(HrPayslipWorkedDays, self).write(vals)
        if (
            self.code == "WORK100"
            and vals.get("number_of_days", "")
            and self.payslip_id.contract_id.resource_calendar_id.fix_days
        ):
            raise ValidationError(_("Number of days should be change."))
        return res
